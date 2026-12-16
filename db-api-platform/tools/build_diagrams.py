#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генерация диаграмм проекта:
  diagrams/schema-physical.png — физическая модель (все таблицы, типы, PK/FK);
  diagrams/er-conceptual.png   — концептуальная ER-диаграмма (сущности и связи);
  diagrams/er.mmd              — ER-диаграмма в формате Mermaid для GitHub.

Схема читается из sql/01_schema.sql (sqlglot), поэтому диаграммы не
расходятся с DDL. Стрелки строятся ортогональным маршрутизатором,
который обходит таблицы (BFS по сетке).

Запуск:  python3 tools/build_diagrams.py
Требуется: pip install sqlglot matplotlib
"""

from __future__ import annotations

import re
from collections import deque
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

import sqlglot
from sqlglot import exp

ROOT = Path(__file__).resolve().parent.parent
SQL = ROOT / "sql"
OUT = ROOT / "diagrams"
OUT.mkdir(exist_ok=True)

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False

HEADER_BG = "#16324f"
BOX_BG = "#ffffff"
BORDER = "#93a8bb"
ARROW = "#8195a8"
TEXT = "#1b2b3a"
PK_COLOR = "#b7791f"
FK_COLOR = "#2c7a7b"

USED_LABELS: list[tuple[float, float]] = []

DOMAIN_COLORS = {
    "actors": "#2b6cb0",
    "lifecycle": "#b7791f",
    "catalog": "#2f855a",
    "consumers": "#6b46c1",
    "usage": "#c53030",
}

DOMAINS = {
    "roles": "actors", "users": "actors", "vendor_managers": "actors",
    "vendor_statuses": "lifecycle", "vendors": "lifecycle",
    "vendor_status_history": "lifecycle", "vendor_reviews": "lifecycle",
    "api_products": "catalog", "api_endpoints": "catalog",
    "plans": "catalog", "plan_quotas": "catalog", "metrics": "catalog",
    "consumer_apps": "consumers", "subscriptions": "consumers", "api_keys": "consumers",
    "quota_usage": "usage", "quota_alerts": "usage", "request_logs": "usage",
}


# ---------------------------------------------------------------------------
# Разбор схемы
# ---------------------------------------------------------------------------
def simplify_type(node: exp.Expression) -> str:
    try:
        raw = node.sql(dialect="mysql").lower()
    except Exception:
        return "?"
    raw = re.sub(r"\s+", " ", raw).replace(" unsigned", "")
    raw = raw.replace("enum( 'get', 'post', 'put', 'patch', 'delete' )", "enum")
    if raw.startswith("enum"):
        return "enum"
    return raw


def parse_schema():
    text = (SQL / "01_schema.sql").read_text(encoding="utf-8")
    tables: dict[str, dict] = {}
    order: list[str] = []
    fks: list[dict] = []
    for stmt in re.split(r";\s*\n", text):
        if not re.search(r"(?i)CREATE\s+TABLE", stmt):
            continue
        parsed = sqlglot.parse_one(stmt, read="mysql")
        name = parsed.this.this.name
        columns = []
        for col_def in parsed.find_all(exp.ColumnDef):
            columns.append({
                "name": col_def.this.name,
                "type": simplify_type(col_def.args.get("kind")),
                "pk": False,
                "fk": False,
            })
        index = {c["name"]: c for c in columns}
        for pk in parsed.find_all(exp.PrimaryKey):
            for col in pk.expressions:
                if col.name in index:
                    index[col.name]["pk"] = True
        for fk in parsed.find_all(exp.ForeignKey):
            child_cols = [c.name for c in fk.expressions]
            ref = fk.args.get("reference")
            parent_node = ref.this
            if isinstance(parent_node, exp.Schema):
                parent = parent_node.this.name
                parent_cols = [c.name for c in parent_node.expressions]
            else:
                parent = parent_node.name
                parent_cols = [c.name for c in ref.expressions]
            for cc, pc in zip(child_cols, parent_cols):
                if cc in index:
                    index[cc]["fk"] = True
                fks.append({"child": name, "child_col": cc, "parent": parent, "parent_col": pc})
        tables[name] = {"columns": columns}
        order.append(name)
    return tables, order, fks


# ---------------------------------------------------------------------------
# Раскладка (в «плоских» координатах: y растёт вниз)
# ---------------------------------------------------------------------------
COL_X = [0, 32, 64, 96, 128, 160]
BOX_W = 26
HEADER_H = 2.6
ROW_H = 1.25
GAP = 4.4

COLUMN_ORDER = {
    0: ["roles", "users", "vendor_managers", "vendor_statuses"],
    1: ["vendors", "vendor_status_history", "vendor_reviews"],
    2: ["api_products", "api_endpoints"],
    3: ["plans", "plan_quotas", "metrics"],
    4: ["consumer_apps", "subscriptions", "api_keys"],
    5: ["quota_usage", "quota_alerts", "request_logs"],
}

MARGIN_TOP = 11
CANVAS_W = 188


def layout(rows_by_table, gap=GAP):
    """Считает геометрию таблиц: y-координаты (сверху вниз) и высоту холста."""
    geoms = {}
    for col, names in COLUMN_ORDER.items():
        y = MARGIN_TOP
        for name in names:
            rows = rows_by_table[name]
            height = HEADER_H + rows * ROW_H + 0.9
            geoms[name] = {"x": COL_X[col], "y": y, "w": BOX_W, "h": height}
            y += height + gap
    canvas_h = max(g["y"] + g["h"] for g in geoms.values()) + 2
    return geoms, canvas_h


def draw_box(ax, name, rows_info, geom, fy, font_row, font_head, domain="catalog"):
    x, w = geom["x"], geom["w"]
    y_top = fy(geom['y'])
    h = geom["h"]
    color = DOMAIN_COLORS.get(domain, HEADER_BG)
    ax.add_patch(FancyBboxPatch((x, y_top - h), w, h,
                                boxstyle="round,pad=0,rounding_size=0.4",
                                linewidth=0.85, edgecolor=BORDER, facecolor=BOX_BG, zorder=4))
    ax.add_patch(FancyBboxPatch((x, y_top - HEADER_H), w, HEADER_H,
                                boxstyle="round,pad=0,rounding_size=0.4",
                                linewidth=0.85, edgecolor=color, facecolor=color, zorder=5))
    ax.text(x + w / 2, y_top - HEADER_H / 2 + 0.02, name, ha="center", va="center",
            color="white", fontsize=font_head, fontweight="bold",
            zorder=6, family="DejaVu Sans Mono")

    cy = y_top - HEADER_H - 0.5
    for col in rows_info:
        badge = "PK" if col["pk"] else ("FK" if col["fk"] else "")
        if badge:
            ax.text(x + 0.55, cy - ROW_H / 2 + 0.05, badge, ha="left", va="center",
                    fontsize=font_row - 1.3, color=PK_COLOR if badge == "PK" else FK_COLOR,
                    fontweight="bold", zorder=6)
        ax.text(x + 2.4, cy - ROW_H / 2 + 0.05, col["name"], ha="left", va="center",
                fontsize=font_row, color=TEXT, zorder=6, family="DejaVu Sans Mono")
        ax.text(x + w - 0.6, cy - ROW_H / 2 + 0.05, col["type"], ha="right", va="center",
                fontsize=font_row - 1.25, color="#6b7d8d", zorder=6, family="DejaVu Sans Mono")
        cy -= ROW_H


# ---------------------------------------------------------------------------
# Ортогональный маршрутизатор (BFS с обходом таблиц)
# ---------------------------------------------------------------------------
class Router:
    STEP = 1.0

    def __init__(self, boxes, canvas_w, canvas_h):
        self.boxes = boxes
        self.w = canvas_w
        self.h = canvas_h
        self.grid_w = int(canvas_w / self.STEP) + 2
        self.grid_h = int(canvas_h / self.STEP) + 2
        self.blocked = set()
        for geom in boxes.values():
            pad = 0.9
            x0 = int((geom["x"] - pad) / self.STEP)
            x1 = int((geom["x"] + geom["w"] + pad) / self.STEP)
            y0 = int((geom["y"] - pad) / self.STEP)
            y1 = int((geom["y"] + geom["h"] + pad) / self.STEP)
            for gx in range(x0, x1 + 1):
                for gy in range(y0, y1 + 1):
                    self.blocked.add((gx, gy))

    def to_cell(self, x, y):
        return (round(x / self.STEP), round(y / self.STEP))

    def free(self, cell):
        return cell not in self.blocked and 0 <= cell[0] < self.grid_w and 0 <= cell[1] < self.grid_h

    def nearest_free(self, cell):
        if self.free(cell):
            return cell
        q = deque([cell])
        seen = {cell}
        while q:
            cur = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nxt = (cur[0] + dx, cur[1] + dy)
                if nxt in seen or not (0 <= nxt[0] < self.grid_w and 0 <= nxt[1] < self.grid_h):
                    continue
                if self.free(nxt):
                    return nxt
                seen.add(nxt)
                q.append(nxt)
        return cell

    def route(self, start_cell, end_cell):
        start = self.nearest_free(start_cell)
        end = self.nearest_free(end_cell)
        if start == end:
            return [start]
        prev = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            if cur == end:
                break
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nxt = (cur[0] + dx, cur[1] + dy)
                if nxt in prev or not self.free(nxt):
                    continue
                prev[nxt] = cur
                q.append(nxt)
        if end not in prev:
            return [start, end]
        path = []
        cur = end
        while cur is not None:
            path.append(cur)
            cur = prev[cur]
        path.reverse()
        # убираем коллинеарные точки
        simplified = [path[0]]
        for i in range(1, len(path) - 1):
            a, b, c = simplified[-1], path[i], path[i + 1]
            if (b[0] - a[0]) * (c[1] - b[1]) != (b[1] - a[1]) * (c[0] - b[0]):
                simplified.append(b)
        simplified.append(path[-1])
        return simplified

    def to_points(self, path):
        return [(c[0] * self.STEP, c[1] * self.STEP) for c in path]


def anchor(geom, side):
    x, y, w, h = geom["x"], geom["y"], geom["w"], geom["h"]
    if side == "l":
        return (x, y + h / 2)
    if side == "r":
        return (x + w, y + h / 2)
    if side == "t":
        return (x + w / 2, y)
    return (x + w / 2, y + h)


def choose_sides(a, b):
    acx, acy = a["x"] + a["w"] / 2, a["y"] + a["h"] / 2
    bcx, bcy = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
    dx, dy = bcx - acx, bcy - acy
    if abs(dx) >= abs(dy):
        return ("r" if dx > 0 else "l"), ("l" if dx > 0 else "r")
    return ("b" if dy > 0 else "t"), ("t" if dy > 0 else "b")


def draw_path(ax, points, color, lw, label=None, fy=lambda v: v, dashed=False, label_pos=0.5,
              obstacles=None):
    pts = [(x, fy(y)) for x, y in points]
    if len(pts) < 2:
        return
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    ax.plot(xs, ys, color=color, linewidth=lw, zorder=2,
            solid_capstyle="round", linestyle="--" if dashed else "-", alpha=0.95)
    ax.annotate("", xy=pts[-1], xytext=pts[-2],
                arrowprops=dict(arrowstyle="-|>", color=color, lw=lw,
                                mutation_scale=11, shrinkA=0, shrinkB=0), zorder=6)
    if label:
        PAD = 0.25
        LABEL_HW, LABEL_HH = 1.25, 0.6      # половина ширины/высоты плашки

        def inside(x, y):
            for (x0, y0, x1, y1) in (obstacles or []):
                ymin, ymax = (y0, y1) if y0 <= y1 else (y1, y0)
                if (x + LABEL_HW >= x0 - PAD and x - LABEL_HW <= x1 + PAD
                        and y + LABEL_HH >= ymin - PAD and y - LABEL_HH <= ymax + PAD):
                    return True
            return False

        segments = sorted(
            ((i, abs(pts[i + 1][0] - pts[i][0]) + abs(pts[i + 1][1] - pts[i][1]))
             for i in range(len(pts) - 1)),
            key=lambda item: item[1], reverse=True,
        )
        mid = (pts[len(pts) // 2][0], pts[len(pts) // 2][1])
        candidates: list[tuple[float, float, float]] = []
        for idx, seg_len in segments:
            if seg_len < 0.8:
                continue
            for t in (0.5, 0.35, 0.65, 0.2, 0.8):
                bx = pts[idx][0] + (pts[idx + 1][0] - pts[idx][0]) * t
                by = pts[idx][1] + (pts[idx + 1][1] - pts[idx][1]) * t
                offsets = [(0.0, 0.0), (1.9, 0.0), (-1.9, 0.0), (0.0, 1.3), (0.0, -1.3), (2.6, 0.0)]
                for ox, oy in offsets:
                    lx, ly = bx + ox, by + oy
                    if not inside(lx, ly):
                        candidates.append((abs(lx - mid[0]) + abs(ly - mid[1]), lx, ly))
        candidates.sort()
        chosen = None
        for _, lx, ly in candidates:
            if all(abs(lx - ux) + abs(ly - uy) > 2.4 for ux, uy in USED_LABELS):
                chosen = (lx, ly)
                break
        if chosen is None and candidates:
            chosen = (candidates[0][1], candidates[0][2])
        if chosen is None:
            chosen = mid
        USED_LABELS.append(chosen)
        ax.text(chosen[0], chosen[1] + 0.15, label, ha="center", va="center",
                fontsize=6.8, color="#3f5670", zorder=8,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.96))


def connect(ax, router, a, b, fy, color, lw, label=None):
    """Строит маршрут между двумя таблицами и рисует его."""
    s_side, e_side = choose_sides(a, b)
    start = anchor(a, s_side)
    end = anchor(b, e_side)
    cells = router.route(router.to_cell(*start), router.to_cell(*end))
    pts = router.to_points(cells)
    if len(pts) < 2:
        pts = [start, end]
    else:
        pts[0] = start
        pts[-1] = end
    obstacles = [(g["x"], fy(g["y"]), g["x"] + g["w"], fy(g["y"] + g["h"]))
                 for g in router.boxes.values()]
    draw_path(ax, pts, color, lw, label=label, fy=fy, obstacles=obstacles)


# ---------------------------------------------------------------------------
# Физическая модель
# ---------------------------------------------------------------------------
def build_physical(tables, fks):
    USED_LABELS.clear()
    geoms, canvas_h = layout({name: len(t["columns"]) for name, t in tables.items()})
    fig, ax = plt.subplots(figsize=(23, canvas_h * 0.17))
    ax.set_xlim(-2, CANVAS_W + 2)
    ax.set_ylim(-3, canvas_h + 9)
    ax.axis("off")

    def fy(v):
        return canvas_h - v

    for name, table in tables.items():
        draw_box(ax, name, table["columns"], geoms[name], fy, font_row=6.3, font_head=7.6,
                 domain=DOMAINS.get(name, "catalog"))

    router = Router(geoms, CANVAS_W + 4, canvas_h + 8)
    drawn = 0
    seen = set()
    for fk in fks:
        pair = (fk["child"], fk["parent"])
        if pair in seen:
            continue
        seen.add(pair)
        connect(ax, router, geoms[fk["child"]], geoms[fk["parent"]], fy, ARROW, 0.7)
        drawn += 1

    ax.text(-2, canvas_h + 7.6,
            "Физическая модель БД api_platform · MySQL 8.0 / InnoDB · 18 таблиц",
            fontsize=15, fontweight="bold", color=TEXT, ha="left", va="top")
    ax.text(-2, canvas_h + 5.4,
            "PK — первичный ключ, FK — внешний ключ; справа от колонки — тип данных. "
            "Стрелки показывают внешние ключи.",
            fontsize=8.8, color="#5b7083", ha="left", va="top")

    fig.tight_layout(pad=0.3)
    path = OUT / "schema-physical.png"
    fig.savefig(path, dpi=160, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print(f"OK: {path} (связей: {drawn})")


# ---------------------------------------------------------------------------
# Концептуальная ER-диаграмма
# ---------------------------------------------------------------------------
CONCEPT_LINKS = [
    ("roles", "users", "1:N"),
    ("users", "vendor_managers", "1:N"),
    ("vendors", "vendor_managers", "M:N"),
    ("vendor_statuses", "vendors", "1:N"),
    ("vendors", "vendor_status_history", "1:N"),
    ("vendors", "vendor_reviews", "1:N"),
    ("vendors", "api_products", "1:N"),
    ("api_products", "api_endpoints", "1:N"),
    ("api_products", "plans", "1:N"),
    ("plans", "plan_quotas", "1:N"),
    ("metrics", "plan_quotas", "1:N"),
    ("consumer_apps", "subscriptions", "M:N"),
    ("plans", "subscriptions", "M:N"),
    ("subscriptions", "api_keys", "1:N"),
    ("subscriptions", "quota_usage", "1:N"),
    ("plan_quotas", "quota_usage", "1:N"),
    ("subscriptions", "quota_alerts", "1:N"),
    ("api_keys", "request_logs", "1:N"),
    ("api_endpoints", "request_logs", "1:N"),
]


def pick_concept_columns(columns, limit=4):
    chosen = []
    for col in columns:
        if col["pk"]:
            chosen.append(col)
            break
    for col in columns:
        if col["fk"] and len(chosen) < limit and col not in chosen:
            chosen.append(col)
        if len([c for c in chosen if c["fk"]]) >= 2:
            break
    for col in columns:
        if len(chosen) >= limit:
            break
        if col not in chosen:
            chosen.append(col)
    return chosen[:limit]


def build_conceptual(tables):
    USED_LABELS.clear()
    rows_by_table = {name: len(pick_concept_columns(t["columns"])) for name, t in tables.items()}
    geoms, canvas_h = layout(rows_by_table)
    fig, ax = plt.subplots(figsize=(22, canvas_h * 0.18))
    ax.set_xlim(-2, CANVAS_W + 2)
    ax.set_ylim(-3, canvas_h + 9)
    ax.axis("off")

    def fy(v):
        return canvas_h - v

    for name, table in tables.items():
        cols = pick_concept_columns(table["columns"])
        draw_box(ax, name, cols, geoms[name], fy, font_row=7.6, font_head=9.1,
                 domain=DOMAINS.get(name, "catalog"))

    router = Router(geoms, CANVAS_W + 4, canvas_h + 8)
    drawn = 0
    for src, dst, label in CONCEPT_LINKS:
        connect(ax, router, geoms[src], geoms[dst], fy, "#4a6076", 1.1, label=label)
        drawn += 1

    ax.text(-2, canvas_h + 8.4,
            "ER-диаграмма: платформа управления API, квотами и жизненным циклом вендоров",
            fontsize=15.5, fontweight="bold", color=TEXT, ha="left", va="top")
    ax.text(-2, canvas_h + 6.2,
            "18 сущностей · связи 1:N и M:N · таблица subscriptions разрешает M:N между "
            "consumer_apps (приложения) и plans (тарифные планы)",
            fontsize=9.2, color="#5b7083", ha="left", va="top")

    lx = 0
    for key, label in (("actors", "пользователи и роли"), ("lifecycle", "жизненный цикл вендора"),
                       ("catalog", "каталог API и квоты"), ("consumers", "подписки и ключи"),
                       ("usage", "потребление и журналы")):
        ax.add_patch(plt.Rectangle((lx, canvas_h + 3.2), 1.5, 1.3,
                                   facecolor=DOMAIN_COLORS[key], edgecolor="none", zorder=6))
        ax.text(lx + 2.0, canvas_h + 3.85, label, fontsize=8.6,
                color="#455a6e", va="center", ha="left", zorder=6)
        lx += 2.0 + len(label) * 0.95

    fig.tight_layout(pad=0.3)
    path = OUT / "er-conceptual.png"
    fig.savefig(path, dpi=170, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print(f"OK: {path} (стрелок: {drawn}/{len(CONCEPT_LINKS)})")


# ---------------------------------------------------------------------------
# Mermaid
# ---------------------------------------------------------------------------
def build_mermaid(tables, fks):
    lines = ["erDiagram"]
    seen = set()
    for fk in fks:
        pair = (fk["parent"], fk["child"])
        if pair in seen:
            continue
        seen.add(pair)
        lines.append(f'    {fk["parent"]} ||--o{{ {fk["child"]} : "FK"')
    for name, table in tables.items():
        lines.append(f"    {name} {{")
        for col in table["columns"]:
            type_name = re.sub(r"[^a-zA-Z0-9_]", "_", col["type"]) or "text"
            key = " PK" if col["pk"] else (" FK" if col["fk"] else "")
            lines.append(f"        {type_name} {col['name']}{key}")
        lines.append("    }")
    path = OUT / "er.mmd"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"OK: {path}")


def main():
    tables, order, fks = parse_schema()
    build_physical(tables, fks)
    build_conceptual(tables)
    build_mermaid(tables, fks)


if __name__ == "__main__":
    main()
