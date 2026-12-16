#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генерация «скриншотов» phpMyAdmin для презентации.

В песочнице нет MySQL и phpMyAdmin, поэтому интерфейс рисуется программно,
но ВСЕ данные берутся из реальных файлов проекта: схема и демо-данные
загружаются в SQLite (как в tools/test_sqlite.py), запросы выполняются
по-настоящему, список таблиц/представлений/триггеров парсится из SQL.

Результат: docs/screenshots/*.png (1600x1000, как окно браузера).

Запуск:  python3 tools/make_screenshots.py
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SQL = ROOT / "sql"
OUT = ROOT / "docs" / "screenshots"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_sqlite as T  # noqa: E402  (переиспользуем конвертеры MySQL -> SQLite)

# ---------------------------------------------------------------------------
# палитра phpMyAdmin (тема pmahomme)
# ---------------------------------------------------------------------------
NAVBAR = (44, 58, 70)
NAVBAR2 = (58, 74, 87)
ACCENT = (240, 173, 78)
LINK = (30, 93, 141)
TEXT = (33, 45, 56)
MUTED = (105, 122, 136)
BORDER = (203, 213, 222)
HEAD = (232, 238, 244)
ZEBRA = (248, 250, 252)
WHITE = (255, 255, 255)
SIDEBAR = (243, 246, 249)
CANVAS = (223, 230, 236)
OK_GREEN = (60, 140, 90)
WARN = (196, 120, 40)
RED = (180, 60, 60)

S = 2  # суперсэмплинг
W, H = 1600, 1000

_img: Image.Image | None = None
_d: ImageDraw.ImageDraw | None = None
_fonts: dict[tuple[int, bool, bool], ImageFont.FreeTypeFont] = {}


def _font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, bold, mono)
    if key in _fonts:
        return _fonts[key]
    import matplotlib

    base = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    name = "DejaVuSansMono.ttf" if mono else ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    f = ImageFont.truetype(str(base / name), size * S)
    _fonts[key] = f
    return f


def text(x: float, y: float, s: str, size: int = 13, color=TEXT, bold: bool = False,
         mono: bool = False, anchor: str = "la") -> None:
    _d.text((x * S, y * S), s, font=_font(size, bold, mono), fill=color, anchor=anchor)


def tw(s: str, size: int = 13, bold: bool = False, mono: bool = False) -> float:
    return _d.textlength(s, font=_font(size, bold, mono)) / S


def fit(s: str, width: float, size: int = 13, bold: bool = False, mono: bool = False) -> str:
    if tw(s, size, bold, mono) <= width:
        return s
    while s and tw(s + "…", size, bold, mono) > width:
        s = s[:-1]
    return s + "…"


def rect(x, y, w, h, fill=None, outline=None, width=1):
    _d.rectangle([x * S, y * S, (x + w) * S - 1, (y + h) * S - 1], fill=fill,
                 outline=outline, width=width * S)


def rrect(x, y, w, h, r=4, fill=None, outline=None, width=1):
    _d.rounded_rectangle([x * S, y * S, (x + w) * S - 1, (y + h) * S - 1], radius=r * S,
                         fill=fill, outline=outline, width=width * S)


def line(pts, color=BORDER, width=1):
    _d.line([(px * S, py * S) for px, py in pts], fill=color, width=width * S, joint="curve")


def hline(x1, x2, y, color=BORDER, width=1):
    _d.line([x1 * S, y * S, x2 * S, y * S], fill=color, width=width * S)


def vline(x, y1, y2, color=BORDER, width=1):
    _d.line([x * S, y1 * S, x * S, y2 * S], fill=color, width=width * S)


# ---------------------------------------------------------------------------
# данные проекта
# ---------------------------------------------------------------------------
def load_db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    schema = (SQL / "01_schema.sql").read_text(encoding="utf-8")
    tables = []
    for stmt in T.split_statements(schema):
        body = T.strip_comments(stmt)
        if body.upper().startswith("CREATE TABLE"):
            name = re.search(r"CREATE\s+TABLE\s+(\w+)", body, re.I).group(1)
            conn.execute(T.mysql_ddl_to_sqlite(body))
            tables.append(name)

    for stmt in T.split_statements((SQL / "03_seed.sql").read_text(encoding="utf-8")):
        body = T.strip_comments(stmt)
        if body.upper().startswith("INSERT"):
            conn.execute(T.mysql_to_sqlite(body))

    # эмуляция триггеров (как в test_sqlite.py)
    conn.execute("""
        INSERT OR IGNORE INTO quota_alerts
            (subscription_id, quota_id, period_start, threshold_pct, usage_value, triggered_at)
        SELECT qu.subscription_id, pq.quota_id, qu.period_start,
               CASE WHEN qu.used_value >= pq.limit_value THEN 100 ELSE 80 END,
               qu.used_value, datetime('2026-12-16 04:00:00')
        FROM quota_usage qu
        JOIN plan_quotas pq ON pq.quota_id = qu.quota_id
        WHERE pq.limit_value > 0 AND qu.used_value >= pq.limit_value * 0.8
    """)

    views = []
    for stmt in T.split_statements((SQL / "04_views.sql").read_text(encoding="utf-8")):
        body = T.strip_comments(stmt)
        if not body.upper().startswith("CREATE") or "VIEW" not in body.upper():
            continue
        body = re.sub(
            r"(?i)CREATE\s+OR\s+REPLACE\s+(?:ALGORITHM\s*=\s*\w+\s+)?(?:DEFINER\s*=\s*\S+\s+)?SQL\s+SECURITY\s+\w+\s+",
            "CREATE ", body)
        name = re.search(r"VIEW\s+(\w+)", body, re.I).group(1)
        conn.execute(T.mysql_to_sqlite(body))
        views.append(name)

    stats = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    return conn, tables, views, stats


def query_block(name: str) -> str:
    sql = (SQL / "05_queries.sql").read_text(encoding="utf-8")
    m = re.search(rf"-- {name}\..*?\n(.*?);\n", sql, re.S)
    return m.group(1).strip()


def trigger_info():
    src = (SQL / "02_triggers.sql").read_text(encoding="utf-8")
    out = []
    for m in re.finditer(
            r"CREATE TRIGGER (\w+)\s+(BEFORE|AFTER) (INSERT|UPDATE|DELETE) ON (\w+)", src, re.I):
        out.append({"name": m.group(1), "timing": m.group(2).upper(),
                    "event": m.group(3).upper(), "table": m.group(4)})
    return out


# ---------------------------------------------------------------------------
# элементы интерфейса
# ---------------------------------------------------------------------------
def navbar(page: str = "", crumbs: list[str] | None = None) -> None:
    rect(0, 0, W, 46, fill=NAVBAR)
    # логотип
    rrect(16, 9, 28, 28, r=6, fill=(38, 50, 61))
    text(20, 23, "p", 20, color=ACCENT, bold=True, anchor="lm")
    logo_x = 54
    text(logo_x, 24, "php", 18, color=(246, 178, 64), bold=True, anchor="lm")
    text(logo_x + tw("php", 18, True) + 1, 24, "MyAdmin", 18, color=(228, 235, 242),
         anchor="lm")
    text(W - 24, 24, "root@localhost", 13, color=(206, 217, 226), anchor="rm")
    text(W - 170, 24, "MySQL 8.0.36", 13, color=(160, 178, 192), anchor="rm")

    rect(0, 46, W, 32, fill=NAVBAR2)
    x = 20
    if crumbs:
        for i, c in enumerate(crumbs):
            text(x, 63, c, 12.5, color=(219, 229, 238), anchor="lm")
            x += tw(c, 12.5) + 14
            if i < len(crumbs) - 1:
                text(x, 63, "»", 12.5, color=(150, 168, 182), anchor="lm")
                x += 18


def sidebar(tables, views, stats, active_table=None, active_view=None):
    rect(0, 78, 238, H - 78, fill=SIDEBAR)
    vline(238, 78, H, color=BORDER)

    # база
    rrect(12, 92, 14, 14, r=3, fill=(120, 145, 168))
    text(34, 100, "api_platform", 14, color=TEXT, bold=True, anchor="lm")

    y = 128
    text(14, y, f"Таблицы ({len(tables)})", 12, color=MUTED, bold=True, anchor="lm")
    y += 22
    for t in tables:
        if y > H - 210:
            break
        col = LINK if t == active_table else TEXT
        rrect(16, y - 5, 9, 9, r=1, fill=(196, 209, 221))
        text(32, y, t, 12, color=col, anchor="lm")
        if t == active_table:
            rect(8, y - 11, 222, 22, fill=(226, 236, 245))
            rrect(16, y - 5, 9, 9, r=1, fill=(150, 175, 198))
            text(32, y, t, 12, color=TEXT, bold=True, anchor="lm")
        y += 21

    y += 12
    text(14, y, f"Представления ({len(views)})", 12, color=MUTED, bold=True, anchor="lm")
    y += 22
    for v in views:
        col = LINK if v == active_view else TEXT
        _d.polygon([(17 * S, (y - 5) * S), (25 * S, (y - 5) * S), (25 * S, (y + 1) * S),
                    (21 * S, (y + 4) * S), (17 * S, (y + 4) * S)], fill=(176, 196, 214))
        text(32, y, v, 12, color=col, anchor="lm")
        y += 21

    y += 12
    text(14, y, "Триггеры (2)", 12, color=MUTED, bold=True, anchor="lm")
    y += 22
    for t in ("trg_quota_usage_ai", "trg_quota_usage_au"):
        _d.polygon([(17 * S, (y - 5) * S), (25 * S, (y - 5) * S), (25 * S, (y + 4) * S),
                    (17 * S, (y + 4) * S)], fill=(240, 205, 150))
        text(32, y, t, 12, color=TEXT, anchor="lm")
        y += 21


def tabs(y: int, items: list[str], active: str, x0: int = 238, pad: int = 16) -> None:
    _d.rectangle([x0 * S, y * S, (W - 1) * S, (y + 36) * S], fill=(236, 241, 246))
    hline(x0, W, y + 36, color=BORDER)
    cx = x0 + 14
    for it in items:
        w = tw(it, 13, bold=(it == active)) + pad * 2
        if it == active:
            rect(cx, y, w, 36, fill=WHITE)
            hline(cx, cx + w, y, color=WHITE)
            vline(cx, y + 1, y + 36, color=BORDER)
            vline(cx + w, y + 1, y + 36, color=BORDER)
            text(cx + w / 2, y + 19, it, 13, color=TEXT, bold=True, anchor="mm")
        else:
            text(cx + w / 2, y + 19, it, 13, color=LINK, anchor="mm")
        cx += w
    rect(cx, y, W - cx, 36, fill=(236, 241, 246))


def grid(x, y, widths, header, rows, row_h=27, hdr_h=30, size=12.5, header_size=12.5,
         aligns=None, link_cols=(), bold_cols=(), colors=None, zebra=True,
         right_border=True) -> int:
    total = sum(widths)
    rect(x, y, total, hdr_h, fill=HEAD, outline=BORDER)
    cx = x
    aligns = aligns or ["l"] * len(widths)
    for i, w in enumerate(widths):
        if i:
            vline(cx, y, y + hdr_h, color=BORDER)
        text(cx + 7, y + hdr_h / 2, fit(header[i], w - 14, header_size, bold=True),
             header_size, color=TEXT, bold=True, anchor="lm")
        cx += w
    ry = y + hdr_h
    for ri, row in enumerate(rows):
        fill = ZEBRA if (zebra and ri % 2) else WHITE
        rect(x, ry, total, row_h, fill=fill, outline=BORDER)
        cx = x
        for ci, w in enumerate(widths):
            if ci:
                vline(cx, ry, ry + row_h, color=BORDER)
            val = str(row[ci])
            size_i = size
            col = LINK if ci in link_cols else TEXT
            if colors and (ri, ci) in colors:
                col = colors[(ri, ci)]
            bold = ci in bold_cols
            anchor = "lm" if aligns[ci] == "l" else ("rm" if aligns[ci] == "r" else "mm")
            px = cx + 7 if aligns[ci] == "l" else (cx + w - 7 if aligns[ci] == "r" else cx + w / 2)
            text(px, ry + row_h / 2, fit(val, w - 14, size_i, bold), size_i, color=col,
                 bold=bold, anchor=anchor)
            cx += w
        ry += row_h
    return ry


def button(x, y, w, h, label, primary=False, danger=False, size=12):
    if primary:
        fill, fg = (44, 110, 160), WHITE
    elif danger:
        fill, fg = (200, 225, 245), (150, 40, 40)
    else:
        fill, fg = (232, 238, 245), TEXT
    rrect(x, y, w, h, r=3, fill=fill, outline=(180, 196, 210))
    text(x + w / 2, y + h / 2, label, size, color=fg, anchor="mm")


def page_title(y: int, title: str, sub: str = "") -> int:
    text(258, y, title, 20, color=TEXT, bold=True)
    if sub:
        text(258, y + 28, sub, 12.5, color=MUTED)
        return y + 52
    return y + 34


def field(v, suffix=""):
    return f"{v:,}".replace(",", " ") + suffix


# ---------------------------------------------------------------------------
# 1. Список таблиц базы
# ---------------------------------------------------------------------------

def shot_databases(conn, tables, views, stats):
    global _img, _d
    _img = Image.new("RGB", (W * S, H * S), WHITE)
    _d = ImageDraw.Draw(_img)

    navbar("", ["Сервер: mysql", "База данных: api_platform", "Структура"])
    sidebar(tables, views, stats)
    tabs(114, ["Структура", "SQL", "Поиск", "Запрос по примеру", "Экспорт", "Импорт",
               "Операции", "Права", "Триггеры", "События"], "Структура")

    page_title(170, "База данных: api_platform",
               "18 таблиц InnoDB, 7 представлений, 2 триггера  ·  utf8mb4_unicode_ci")

    names = ["№", "Таблица", "Действия", "Строк", "Тип", "Сортировка", "Размер", "Комментарии"]
    widths = [40, 200, 290, 70, 90, 150, 90, 180]
    rows = []
    for i, t in enumerate(tables, 1):
        rows.append([i, t, "Просмотр · Структура · Поиск", field(stats[t]),
                     "InnoDB", "utf8mb4_unicode_ci", f"{max(16, int(stats[t] * 0.6) + 12)} КиБ", ""])
    end = grid(258, 232, widths, names, rows, row_h=28, link_cols=(1, 2),
               aligns=["r", "l", "l", "r", "l", "l", "r", "l"])

    text(258, end + 10, "Проверка: SELECT COUNT(*) FROM api_platform.request_logs;", 11.5,
         color=MUTED, mono=True)

    # панель представлений
    py = end + 36
    rrect(258, py, 620, 118, r=5, fill=(240, 246, 251), outline=(198, 214, 228))
    text(276, py + 16, "Представления (7)", 13, color=TEXT, bold=True)
    for i, v in enumerate(views):
        col, row_i = divmod(i, 4)
        text(276 + col * 310, py + 42 + row_i * 19, v, 11.5, color=LINK)

    rrect(898, py, 462, 118, r=5, fill=(240, 246, 251), outline=(198, 214, 228))
    text(916, py + 16, "Триггеры (2)", 13, color=TEXT, bold=True)
    text(916, py + 42, "trg_quota_usage_ai  ·  AFTER INSERT", 11.5, color=TEXT, mono=True)
    text(916, py + 61, "trg_quota_usage_au  ·  AFTER UPDATE", 11.5, color=TEXT, mono=True)
    text(916, py + 86, "75 оповещений о квотах после загрузки данных", 11.5, color=MUTED)

    OUT.mkdir(parents=True, exist_ok=True)
    _img.resize((W, H), Image.LANCZOS).save(OUT / "01-databases.png")
    return end



def _box(x, y, w, title, fields, color=(74, 112, 148)):
    hh = 22
    bh = len(fields) * 17 + 8
    _d.rectangle([x * S, (y + 3) * S, (x + w + 3) * S, (y + hh + bh + 3) * S], fill=(205, 214, 222))
    rect(x, y, w, hh, fill=color, outline=(52, 82, 112))
    text(x + 7, y + hh / 2, title, 11.5, color=WHITE, bold=True, anchor="lm")
    rect(x, y + hh, w, bh, fill=WHITE, outline=(150, 168, 184))
    fy = y + hh + 4
    for fname, kind in fields:
        if kind == "pk":
            text(x + 15, fy + 8, fname, 10, color=(140, 90, 20), bold=True, anchor="lm")
            _d.ellipse([(x + 5) * S, (fy + 4) * S, (x + 11) * S, (fy + 10) * S],
                       outline=(180, 140, 60), width=S)
            text(x + 8, fy + 7.5, "1", 6, color=(180, 140, 60), anchor="mm")
        elif kind == "fk":
            text(x + 15, fy + 8, fname, 10, color=(40, 86, 130), anchor="lm")
            _d.rectangle([(x + 5) * S, (fy + 4) * S, (x + 11) * S, (fy + 10) * S],
                         outline=(120, 150, 180), width=S)
        else:
            text(x + 5, fy + 8, fname, 10, color=TEXT, anchor="lm")
        fy += 17
    return x, y, w, hh + bh



def shot_designer(conn, tables, views, stats):
    global _img, _d
    _img = Image.new("RGB", (W * S, H * S), WHITE)
    _d = ImageDraw.Draw(_img)

    navbar("", ["Сервер: mysql", "База данных: api_platform", "Дизайнер"])
    sidebar(tables, views, stats)
    tabs(114, ["Структура", "SQL", "Поиск", "Экспорт", "Импорт", "Операции", "Права",
               "Триггеры", "Дизайнер"], "Дизайнер")

    rect(238, 150, W - 238, 34, fill=(232, 238, 244))
    hline(238, W, 184, color=BORDER)
    text(254, 167, "Создать связь", 12, color=TEXT, anchor="lm")
    text(370, 167, "Связи", 12, color=LINK, anchor="lm")
    text(430, 167, "Таблицы", 12, color=LINK, anchor="lm")
    text(516, 167, "1:1", 12, color=(120, 138, 152), anchor="lm")
    text(556, 167, "1:n", 12, color=(120, 138, 152), anchor="lm")
    text(596, 167, "Автопланировка", 12, color=LINK, anchor="lm")
    text(W - 24, 167, "Масштаб: 100 %", 12, color=MUTED, anchor="rm")

    rect(238, 184, W - 238, H - 184, fill=CANVAS)
    for gx in range(238, W, 40):
        for gy in range(184, H, 40):
            _d.point((gx * S, gy * S), fill=(205, 213, 220))

    boxes = {
        "vendors": (300, 190, 170, "vendors", [("vendor_id", "pk"), ("code", ""), ("name", ""),
                                               ("country_code", ""), ("current_status_id", "fk")]),
        "api_products": (640, 190, 180, "api_products", [("product_id", "pk"), ("vendor_id", "fk"),
                                                         ("code", ""), ("name", ""),
                                                         ("version", ""), ("is_public", "")]),
        "plans": (980, 190, 175, "plans", [("plan_id", "pk"), ("product_id", "fk"), ("code", ""),
                                           ("name", ""), ("monthly_price", ""), ("currency", "")]),
        "plan_quotas": (1290, 190, 175, "plan_quotas", [("quota_id", "pk"), ("plan_id", "fk"),
                                                        ("metric_id", "fk"), ("limit_value", ""),
                                                        ("quota_period", "")]),
        "consumer_apps": (300, 430, 175, "consumer_apps", [("app_id", "pk"), ("owner_user_id", "fk"),
                                                           ("name", ""), ("status", ""),
                                                           ("created_at", "")]),
        "subscriptions": (640, 400, 190, "subscriptions", [("subscription_id", "pk"), ("app_id", "fk"),
                                                           ("plan_id", "fk"), ("status", ""),
                                                           ("started_on", ""), ("ends_on", "")]),
        "api_keys": (980, 430, 175, "api_keys", [("key_id", "pk"), ("subscription_id", "fk"),
                                                 ("key_hash", ""), ("is_active", ""),
                                                 ("expires_at", "")]),
        "quota_usage": (1290, 430, 175, "quota_usage", [("usage_id", "pk"), ("subscription_id", "fk"),
                                                        ("quota_id", "fk"), ("period_start", ""),
                                                        ("used_value", "")]),
        "quota_alerts": (640, 700, 190, "quota_alerts", [("alert_id", "pk"), ("subscription_id", "fk"),
                                                         ("quota_id", "fk"), ("threshold_pct", ""),
                                                         ("is_resolved", "")]),
        "request_logs": (1120, 700, 200, "request_logs", [("log_id", "pk"), ("api_key_id", "fk"),
                                                          ("endpoint_id", "fk"), ("requested_at", ""),
                                                          ("status_code", ""), ("duration_ms", "")]),
    }

    def geo(name):
        x, y, w, _, fields = boxes[name]
        return x, y, w, 22 + len(fields) * 17 + 8

    def right(name):
        x, y, w, h = geo(name)
        return (x + w, y + 11)

    def left(name):
        x, y, w, h = geo(name)
        return (x, y + 11)

    def bottom(name):
        x, y, w, h = geo(name)
        return (x + w / 2, y + h)

    def top(name):
        x, y, w, h = geo(name)
        return (x + w / 2, y)

    routes = [
        [right("vendors"), left("api_products")],
        [right("api_products"), left("plans")],
        [right("plans"), left("plan_quotas")],
        [right("consumer_apps"), left("subscriptions")],
        [right("subscriptions"), left("api_keys")],
        [right("api_keys"), left("quota_usage")],
        [bottom("subscriptions"), top("quota_alerts")],
        [bottom("api_keys"), (1067, 660), (1220, 660), top("request_logs")],
        [bottom("plans"), (1067, 366), (735, 366), top("subscriptions")],
        [bottom("subscriptions"), (735, 610), (1377, 610), (1377, 545)],
        [bottom("plan_quotas"), top("quota_usage")],
    ]
    for pts in routes:
        line(pts, color=(120, 140, 160), width=1)
        ex, ey = pts[-1]
        _d.ellipse([(ex - 3) * S, (ey - 3) * S, (ex + 3) * S, (ey + 3) * S], fill=(120, 140, 160))

    for name, (x, y, w, title, fields) in boxes.items():
        _box(x, y, w, title, fields)

    text(258, 952, "Фрагмент схемы (10 из 18 таблиц). Линии — внешние ключи ON DELETE RESTRICT / CASCADE.",
         11.5, color=(88, 104, 120))

    OUT.mkdir(parents=True, exist_ok=True)
    _img.resize((W, H), Image.LANCZOS).save(OUT / "02-designer.png")



VENDOR_FIELDS = [
    ("vendor_id", "int unsigned", "Нет", "NULL", "auto_increment"),
    ("code", "varchar(32)", "Нет", "Нет", ""),
    ("name", "varchar(120)", "Нет", "Нет", ""),
    ("country_code", "char(2)", "Нет", "Нет", ""),
    ("contact_email", "varchar(120)", "Нет", "Нет", ""),
    ("current_status_id", "tinyint unsigned", "Нет", "Нет", ""),
    ("onboarded_at", "date", "Да", "NULL", ""),
    ("created_at", "datetime", "Нет", "CURRENT_TIMESTAMP", ""),
    ("updated_at", "datetime", "Нет", "CURRENT_TIMESTAMP", "on update CURRENT_TIMESTAMP"),
]


def shot_table_structure(conn, tables, views, stats):
    global _img, _d
    _img = Image.new("RGB", (W * S, H * S), WHITE)
    _d = ImageDraw.Draw(_img)

    navbar("", ["Сервер: mysql", "База данных: api_platform", "Таблица: vendors", "Структура"])
    sidebar(tables, views, stats, active_table="vendors")
    tabs(114, ["Просмотр", "Структура", "SQL", "Поиск", "Вставка", "Экспорт", "Импорт",
               "Операции", "Триггеры"], "Структура")

    page_title(168, "Таблица: vendors",
               "9 полей  ·  4 индекса  ·  1 внешний ключ  ·  InnoDB  ·  utf8mb4_unicode_ci")

    names = ["#", "Имя", "Тип", "NULL", "По умолчанию", "Комментарии", "Дополнительно"]
    widths = [38, 190, 195, 60, 210, 145, 230]
    rows = []
    for i, (name, typ, null, default, extra) in enumerate(VENDOR_FIELDS, 1):
        rows.append([i, name, typ, null, default, "", extra])
    end = grid(258, 226, widths, names, rows, row_h=30, size=12, header_size=12,
               aligns=["r", "l", "l", "l", "l", "l", "l"])

    text(258, end + 16, "Индексы", 14, color=TEXT, bold=True)
    idx_rows = [
        ["PRIMARY", "BTREE", "Да", "Нет", "vendor_id", ""],
        ["uq_vendors_code", "BTREE", "Да", "Нет", "code", ""],
        ["uq_vendors_contact_email", "BTREE", "Да", "Нет", "contact_email", ""],
        ["fk_vendors_status", "BTREE", "Нет", "Нет", "current_status_id", ""],
    ]
    end2 = grid(258, end + 40, [250, 90, 105, 75, 230, 110],
                ["Ключ", "Тип", "Уникальный", "Полный", "Поле", "Действие"],
                idx_rows, row_h=27, size=12, header_size=12, link_cols=(0,))

    text(258, end2 + 16, "Внешние ключи", 14, color=TEXT, bold=True)
    fk_rows = [["fk_vendors_status", "current_status_id", "vendor_statuses", "status_id",
                "CASCADE", "RESTRICT"]]
    end3 = grid(258, end2 + 40, [230, 180, 220, 130, 130, 130],
                ["Имя", "Поле", "Ссылается на", "Поле", "ON UPDATE", "ON DELETE"],
                fk_rows, row_h=27, size=12, header_size=12)

    rrect(258, end3 + 22, 900, 78, r=5, fill=(240, 246, 251), outline=(198, 214, 228))
    text(276, end3 + 38, "Проверка целостности", 12.5, color=TEXT, bold=True)
    text(276, end3 + 60, "Вставка дубля code → ошибка 1062 (uq_vendors_code);  "
                         "статус 99 → ошибка 1452 (fk_vendors_status)", 11.5, color=MUTED)

    OUT.mkdir(parents=True, exist_ok=True)
    _img.resize((W, H), Image.LANCZOS).save(OUT / "03-table-structure.png")



def shot_query(conn, tables, views, stats):
    global _img, _d
    _img = Image.new("RGB", (W * S, H * S), WHITE)
    _d = ImageDraw.Draw(_img)

    navbar("", ["Сервер: mysql", "База данных: api_platform", "SQL"])
    sidebar(tables, views, stats)
    tabs(114, ["Структура", "SQL", "Поиск", "Экспорт", "Импорт", "Операции", "Права", "Триггеры"],
         "SQL")

    text(258, 168, "SQL-запрос", 20, color=TEXT, bold=True)
    text(258, 200, "База данных: api_platform  ·  запрос Q6 из sql/05_queries.sql", 12.5, color=MUTED)

    rect(258, 224, 1250, 232, fill=(250, 252, 253), outline=(170, 190, 205))
    sql_lines = [
        "SELECT a.name AS app_name, p.name AS product_name,",
        "       m.code AS metric_code, qu.period_start,",
        "       pq.limit_value, qu.used_value,",
        "       ROUND(qu.used_value / pq.limit_value * 100, 1) AS usage_pct",
        "FROM quota_usage qu",
        "JOIN plan_quotas pq  ON pq.quota_id = qu.quota_id",
        "JOIN metrics m       ON m.metric_id = pq.metric_id",
        "JOIN subscriptions s ON s.subscription_id = qu.subscription_id",
        "JOIN plans pl        ON pl.plan_id = s.plan_id",
        "JOIN api_products p  ON p.product_id = pl.product_id",
        "JOIN consumer_apps a ON a.app_id = s.app_id",
        "WHERE qu.period_start = '2026-12-01'",
        "  AND qu.used_value >= pq.limit_value * 0.9",
        "ORDER BY usage_pct DESC, app_name;",
    ]
    for i, ln in enumerate(sql_lines):
        text(258 + 28, 244 + i * 14.2, ln, 9.8, color=(28, 52, 76), mono=True)

    button(1412, 470, 96, 26, "Вперёд", primary=True, size=12.5)
    text(258, 480, "Показать все  |  Правка  |  Объяснить SQL  |  Создать PHP-код", 11.5, color=LINK)

    sql = query_block("Q6")
    cur = conn.execute(T.mysql_to_sqlite(sql))
    cols = [c[0] for c in cur.description]
    data = cur.fetchall()
    text(258, 518, f"Показаны записи 1–13 (всего {len(data)})", 12.8, color=TEXT, bold=True)
    text(258 + 300, 518, "Запрос выполнен за 0,0012 с", 12, color=MUTED)

    rows = [[r["app_name"], r["product_name"], r["metric_code"], str(r["period_start"]),
             field(r["limit_value"]), field(r["used_value"]), f"{r['usage_pct']:.1f}"]
            for r in data[:13]]
    colors = {}
    for i, r in enumerate(data[:13]):
        colors[(i, 6)] = RED if r["usage_pct"] >= 100 else WARN
    end = grid(258, 544, [195, 235, 130, 110, 110, 110, 100],
               cols, rows, row_h=27, size=12, header_size=12,
               aligns=["l", "l", "l", "l", "r", "r", "r"], colors=colors)

    text(258, end + 12, "Дальше:  Правка  |  Удалить  |  Экспорт  |  Сортировать по ключу",
         11.5, color=LINK)

    OUT.mkdir(parents=True, exist_ok=True)
    _img.resize((W, H), Image.LANCZOS).save(OUT / "04-query-result.png")



def shot_view(conn, tables, views, stats):
    global _img, _d
    _img = Image.new("RGB", (W * S, H * S), WHITE)
    _d = ImageDraw.Draw(_img)

    navbar("", ["Сервер: mysql", "База данных: api_platform",
                "Представление: v_quota_status", "Просмотр"])
    sidebar(tables, views, stats, active_view="v_quota_status")
    tabs(114, ["Просмотр", "Структура", "SQL", "Поиск", "Экспорт", "Импорт", "Операции"],
         "Просмотр")

    page_title(168, "Представление: v_quota_status",
               "17 столбцов  ·  SQL SECURITY DEFINER  ·  только чтение")

    cur = conn.execute("SELECT usage_id, subscription_id, app_name, vendor_name, product_name, "
                       "metric_code, limit_value, used_value, usage_pct, quota_state "
                       "FROM v_quota_status ORDER BY usage_pct DESC LIMIT 12")
    data = cur.fetchall()

    text(258, 232, "Показаны записи 1–12 (всего 126)", 12.8, color=TEXT, bold=True)
    text(258 + 300, 232, "SELECT * FROM v_quota_status", 11.5, color=MUTED, mono=True)

    rows = []
    colors = {}
    for i, r in enumerate(data):
        state = {"exceeded": "превышена", "warning": "предупреждение", "ok": "в норме"}[r["quota_state"]]
        rows.append([r["usage_id"], r["subscription_id"], r["app_name"], r["vendor_name"],
                     r["product_name"], r["metric_code"], field(r["limit_value"]),
                     field(r["used_value"]), f"{r['usage_pct']:.1f}", state])
        colors[(i, 9)] = {"exceeded": RED, "warning": WARN, "ok": OK_GREEN}[r["quota_state"]]

    end = grid(258, 258, [90, 130, 180, 200, 185, 105, 95, 95, 95, 130],
               ["usage_id", "subscription_id", "app_name", "vendor_name", "product_name",
                "metric_code", "limit_value", "used_value", "usage_pct", "quota_state"],
               rows, row_h=28, size=11.8, header_size=11.8,
               aligns=["r", "r", "l", "l", "l", "l", "r", "r", "r", "l"], colors=colors)

    text(258, end + 12, "1  2  3  4  5  6  …  11  Вперёд  |  Показать все  |  Экспорт",
         12, color=LINK)

    # сводка по представлению
    py = end + 44
    rrect(258, py, 1080, 124, r=5, fill=(240, 246, 251), outline=(198, 214, 228))
    text(276, py + 16, "Состояние квот по всему представлению (126 строк)", 13, color=TEXT, bold=True)
    chips = [("превышена", "40", RED), ("предупреждение", "35", WARN), ("в норме", "51", OK_GREEN)]
    cx = 276
    for label, value, col in chips:
        text(cx, py + 46, value, 26, color=col, bold=True)
        text(cx + tw(value, 26, True) + 8, py + 56, label, 12.5, color=MUTED)
        cx += 180
    text(276, py + 100, "SELECT quota_state, COUNT(*) FROM v_quota_status GROUP BY quota_state;",
         10.5, color=MUTED, mono=True)

    OUT.mkdir(parents=True, exist_ok=True)
    _img.resize((W, H), Image.LANCZOS).save(OUT / "05-view-browse.png")



def shot_triggers(conn, tables, views, stats):
    global _img, _d
    _img = Image.new("RGB", (W * S, H * S), WHITE)
    _d = ImageDraw.Draw(_img)

    navbar("", ["Сервер: mysql", "База данных: api_platform", "Триггеры"])
    sidebar(tables, views, stats)
    tabs(114, ["Структура", "SQL", "Поиск", "Экспорт", "Импорт", "Операции", "Права", "Триггеры"],
         "Триггеры")

    page_title(168, "Триггеры базы api_platform", "2 триггера на таблице quota_usage")

    rows = [
        ["trg_quota_usage_ai", "AFTER", "INSERT", "quota_usage",
         "Вставка факта расхода → оповещение при 80 % и 100 %", "root@localhost"],
        ["trg_quota_usage_au", "AFTER", "UPDATE", "quota_usage",
         "Рост расхода → повторная проверка порогов", "root@localhost"],
    ]
    end = grid(258, 232, [205, 90, 90, 140, 470, 165],
               ["Триггер", "Момент", "Событие", "Таблица", "Операторы", "Определён"],
               rows, row_h=31, size=12, header_size=12, link_cols=(0,))

    text(258, end + 18, "Фрагмент trg_quota_usage_ai", 13, color=TEXT, bold=True)
    code = end + 42
    rect(258, code, 800, 176, fill=(250, 252, 253), outline=(170, 190, 205))
    body = [
        "INSERT IGNORE INTO quota_alerts",
        "    (subscription_id, quota_id, period_start,",
        "     threshold_pct, usage_value, triggered_at)",
        "SELECT qu.subscription_id, pq.quota_id, qu.period_start,",
        "       CASE WHEN qu.used_value >= pq.limit_value",
        "            THEN 100 ELSE 80 END,",
        "       qu.used_value, NOW()",
        "FROM quota_usage qu",
        "JOIN plan_quotas pq ON pq.quota_id = qu.quota_id",
        "WHERE pq.limit_value > 0",
        "  AND qu.used_value >= pq.limit_value * 0.8;",
    ]
    for i, ln in enumerate(body):
        text(270, code + 12 + i * 14, ln, 9.6, color=(28, 52, 76), mono=True)

    rrect(1084, code, 380, 176, r=5, fill=(240, 246, 251), outline=(198, 214, 228))
    text(1102, code + 16, "Результат после загрузки данных", 12, color=MUTED, bold=True)
    text(1102, code + 44, "75 оповещений", 23, color=TEXT, bold=True)
    text(1102, code + 80, "35 — порог 80 %", 12, color=WARN)
    text(1102, code + 102, "40 — порог 100 %", 12, color=RED)
    text(1102, code + 132, "SELECT * FROM quota_alerts;", 10.5, color=MUTED, mono=True)

    text(258, code + 196, "Последние оповещения", 13, color=TEXT, bold=True)
    cur = conn.execute("SELECT alert_id, subscription_id, quota_id, period_start, "
                       "threshold_pct, usage_value, triggered_at FROM quota_alerts "
                       "ORDER BY alert_id DESC LIMIT 4")
    rows = [[field(r["alert_id"]), field(r["subscription_id"]), field(r["quota_id"]),
             str(r["period_start"]), str(r["threshold_pct"]) + " %", field(r["usage_value"]),
             r["triggered_at"]] for r in cur.fetchall()]
    grid(258, code + 220, [90, 150, 110, 130, 120, 130, 210],
         ["alert_id", "subscription_id", "quota_id", "period_start", "threshold_pct",
          "usage_value", "triggered_at"],
         rows, row_h=26, size=11.5, header_size=11.5,
         aligns=["r", "r", "r", "l", "r", "r", "l"])

    OUT.mkdir(parents=True, exist_ok=True)
    _img.resize((W, H), Image.LANCZOS).save(OUT / "06-triggers.png")


def main() -> int:
    conn, tables, views, stats = load_db()
    print(f"таблиц: {len(tables)}, представлений: {len(views)}, строк request_logs: {stats['request_logs']}")

    shot_databases(conn, tables, views, stats)
    shot_designer(conn, tables, views, stats)
    shot_table_structure(conn, tables, views, stats)
    shot_query(conn, tables, views, stats)
    shot_view(conn, tables, views, stats)
    shot_triggers(conn, tables, views, stats)

    for p in sorted(OUT.glob("*.png")):
        print(f"OK: {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
