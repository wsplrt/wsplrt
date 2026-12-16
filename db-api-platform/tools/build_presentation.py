#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сборка презентации docs/Презентация_API_платформа.pptx (13 слайдов + заметки).

Скриншоты phpMyAdmin берутся из docs/screenshots (генерируются tools/make_screenshots.py).

Запуск:  python3 tools/build_presentation.py
Требуется: pip install python-pptx
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "Презентация_API_платформа.pptx"
DIAG = ROOT / "diagrams"
SHOTS = ROOT / "docs" / "screenshots"

NAVY = RGBColor(0x16, 0x32, 0x4F)
NAVY_LIGHT = RGBColor(0x24, 0x48, 0x6B)
ORANGE = RGBColor(0xB7, 0x79, 0x1F)
GREEN = RGBColor(0x2F, 0x85, 0x5A)
PURPLE = RGBColor(0x6B, 0x46, 0xC1)
RED = RGBColor(0xC5, 0x30, 0x30)
GRAY = RGBColor(0x5B, 0x70, 0x83)
TEXT = RGBColor(0x1B, 0x2B, 0x3A)
LIGHT = RGBColor(0xF4, 0xF6, 0xF8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BORDER = RGBColor(0xD5, 0xDF, 0xE8)

FONT = "Calibri"
MONO = "Consolas"

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]


# ---------------------------------------------------------------------------
# помощники
# ---------------------------------------------------------------------------
def slide():
    return prs.slides.add_slide(BLANK)


def rect(s, x, y, w, h, fill=None, line=None, shape=MSO_SHAPE.RECTANGLE, radius=None):
    shp = s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(1)
    shp.shadow.inherit = False
    if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        shp.adjustments[0] = radius
    return shp


def text(s, x, y, w, h, content, size=16, color=TEXT, bold=False, align=PP_ALIGN.LEFT,
         font=FONT, anchor=MSO_ANCHOR.TOP, spacing=1.0, italic=False):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    lines = content.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        run = p.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color
        run.font.name = font
    return box


def bullets(s, x, y, w, h, items, size=15, color=TEXT, gap=8, marker_color=ORANGE):
    box = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        p.line_spacing = 1.0
        mark = p.add_run()
        mark.text = "•  "
        mark.font.size = Pt(size)
        mark.font.color.rgb = marker_color
        mark.font.bold = True
        mark.font.name = FONT
        run = p.add_run()
        run.text = item
        run.font.size = Pt(size)
        run.font.color.rgb = color
        run.font.name = FONT
    return box


def header(s, number: str, title: str, subtitle: str = "") -> None:
    rect(s, 0, 0, 13.333, 0.08, fill=NAVY)
    text(s, 0.7, 0.35, 1.2, 0.4, number, size=13, color=ORANGE, bold=True)
    text(s, 1.35, 0.32, 11.3, 0.6, title, size=27, color=NAVY, bold=True)
    if subtitle:
        text(s, 1.37, 0.98, 11.3, 0.4, subtitle, size=13, color=GRAY)


def footer(s, index: int) -> None:
    rect(s, 0.7, 7.02, 11.93, 0.012, fill=BORDER)
    text(s, 0.7, 7.1, 9.5, 0.3,
         "База данных для платформы управления API, квотами и жизненным циклом вендоров",
         size=9, color=GRAY)
    text(s, 11.9, 7.1, 0.75, 0.3, f"{index} / 13", size=9, color=GRAY, align=PP_ALIGN.RIGHT)


def code_box(s, x, y, w, h, code, size=11, title=None):
    rect(s, x, y, w, h, fill=RGBColor(0xF7, 0xF9, 0xFB), line=BORDER,
         shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.03)
    top = y + 0.12
    if title:
        text(s, x + 0.22, y + 0.12, w - 0.4, 0.28, title, size=10, color=GRAY, bold=True)
        top = y + 0.46
    box = s.shapes.add_textbox(Inches(x + 0.22), Inches(top), Inches(w - 0.44), Inches(h - (top - y) - 0.1))
    tf = box.text_frame
    tf.word_wrap = False
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    for i, line in enumerate(code.rstrip("\n").split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = 0.95
        run = p.add_run()
        run.text = line if line else " "
        run.font.size = Pt(size)
        run.font.name = MONO
        run.font.color.rgb = RGBColor(0x1F, 0x36, 0x4A)


def notes(s, content: str) -> None:
    s.notes_slide.notes_text_frame.text = content


def chip(s, x, y, w, h, label, fill, text_color=WHITE, size=11):
    rect(s, x, y, w, h, fill=fill, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.28)
    text(s, x, y + h / 2 - 0.14, w, 0.3, label, size=size, color=text_color,
         align=PP_ALIGN.CENTER, bold=True)


def add_image_fit(s, path, x, y, w, h):
    from PIL import Image
    with Image.open(path) as img:
        iw, ih = img.size
    ratio = min(w / iw, h / ih)
    nw, nh = iw * ratio, ih * ratio
    s.shapes.add_picture(str(path), Inches(x + (w - nw) / 2), Inches(y + (h - nh) / 2),
                         Inches(nw), Inches(nh))


# ---------------------------------------------------------------------------
# 1. Титульный
# ---------------------------------------------------------------------------
s = slide()
rect(s, 0, 0, 13.333, 7.5, fill=NAVY)
rect(s, 0.9, 1.15, 0.09, 1.5, fill=ORANGE)
text(s, 1.25, 1.1, 10, 0.4, "ИТОГОВЫЙ ПРОЕКТ · «ОСНОВЫ ПРОЕКТИРОВАНИЯ БАЗ ДАННЫХ»",
     size=13, color=RGBColor(0xC9, 0xD6, 0xE2), bold=True)
text(s, 1.25, 1.55, 11, 1.9,
     "База данных для платформы\nуправления API, квотами\nи жизненным циклом вендоров",
     size=38, color=WHITE, bold=True, spacing=1.05)
text(s, 1.25, 3.95, 10, 0.5, "MySQL 8.0 / MariaDB  ·  phpMyAdmin  ·  InnoDB  ·  utf8mb4",
     size=15, color=RGBColor(0x9F, 0xB8, 0xCC))
text(s, 1.25, 4.55, 10, 0.9, "[ФИО студента]   ·   группа [группа]   ·   2026 / 2027",
     size=15, color=WHITE)

chips = [("18 таблиц", ORANGE), ("7 представлений", GREEN), ("2 триггера", PURPLE),
         ("15 запросов", RED), ("6 ролей доступа", NAVY_LIGHT)]
cx = 1.25
for label, color in chips:
    width = 0.28 + len(label) * 0.105
    chip(s, cx, 5.65, width, 0.42, label, color, size=11)
    cx += width + 0.18

text(s, 1.25, 6.55, 11, 0.4, "Практическая часть выполнена в phpMyAdmin: схема, запросы, представления, права",
     size=12, color=RGBColor(0x8F, 0xA6, 0xB9), italic=True)
notes(s, "Здравствуйте! Меня зовут [ФИО], группа [группа]. Тема моего проекта — база данных "
         "для платформы управления API, квотами и жизненным циклом вендоров. СУБД — MySQL, "
         "вся практическая часть выполнена в phpMyAdmin.")

# ---------------------------------------------------------------------------
# 2. Цель и задачи
# ---------------------------------------------------------------------------
s = slide()
header(s, "01", "Цель и задачи проекта")
rect(s, 0.7, 1.55, 4.6, 2.2, fill=NAVY, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.05)
text(s, 1.0, 1.75, 4.0, 0.3, "ЦЕЛЬ", size=12, color=RGBColor(0xF0, 0xC9, 0x8B), bold=True)
text(s, 1.0, 2.1, 4.0, 1.5,
     "Спроектировать и реализовать БД, которая ведёт вендоров от заявки до архива "
     "и считает потребление API по квотам.",
     size=16, color=WHITE, spacing=1.05)

text(s, 5.75, 1.55, 6.9, 0.35, "ЗАДАЧИ", size=12, color=ORANGE, bold=True)
tasks = [
    ("1", "Проанализировать предметную область, выделить сущности", GREEN),
    ("2", "Построить ER-диаграмму и перейти к реляционной модели", GREEN),
    ("3", "Привести модель к 3НФ, создать физическую модель", ORANGE),
    ("4", "Написать SQL: таблицы, запросы, представления", PURPLE),
    ("5", "Распределить права доступа между ролями", RED),
]
ty = 1.95
for num, label, color in tasks:
    rect(s, 5.75, ty, 0.4, 0.4, fill=color, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.2)
    text(s, 5.75, ty + 0.06, 0.4, 0.3, num, size=12.5, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    text(s, 6.3, ty + 0.04, 6.2, 0.45, label, size=14, color=TEXT)
    ty += 0.6

rect(s, 0.7, 4.85, 11.93, 1.95, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04)
text(s, 1.0, 4.97, 11.3, 0.3, "РЕЗУЛЬТАТ ПРОЕКТА", size=12, color=GRAY, bold=True)
results = [
    ("18", "таблиц InnoDB\nв 3НФ"),
    ("23", "внешних ключа\nи связей"),
    ("7", "представлений\nдля отчётов"),
    ("2", "триггера\nконтроля квот"),
    ("6", "ролей\nдоступа"),
]
rx = 1.0
for value, label in results:
    text(s, rx, 5.3, 1.6, 0.55, value, size=30, color=NAVY, bold=True)
    text(s, rx, 5.92, 2.1, 0.75, label, size=11.5, color=GRAY, spacing=1.0)
    rx += 2.3
footer(s, 2)
notes(s, "Цель — спроектировать БД, которая ведёт вендоров от заявки до архива и считает "
         "потребление API по квотам. Задачи: анализ, ER-диаграмма, реляционная модель и 3НФ, "
         "физическая модель, запросы, представления, права доступа.")

# ---------------------------------------------------------------------------
# 3. Предметная область
# ---------------------------------------------------------------------------
s = slide()
header(s, "02", "Предметная область", "Платформа — посредник между поставщиками API и приложениями-потребителями")

METRICS = {
    "ПОСТАВЩИКИ": "9 вендоров · 30 переходов",
    "КАТАЛОГ И ТАРИФЫ": "14 API · 43 эндпоинта",
    "ПОТРЕБИТЕЛИ": "12 приложений · 26 подписок",
}

columns = [
    ("ПОСТАВЩИКИ", ORANGE, ["Онбординг вендоров", "Аккредитация и SLA", "API-продукты и версии", "Статусы жизненного цикла"]),
    ("КАТАЛОГ И ТАРИФЫ", GREEN, ["Тарифные планы", "Квоты по метрикам", "Лимиты и сверхлимит", "Публикация каталога"]),
    ("ПОТРЕБИТЕЛИ", PURPLE, ["Приложения клиентов", "Подписки на планы", "API-ключи и отзыв", "Учёт потребления"]),
]
cx = 0.7
for title, color, items in columns:
    rect(s, cx, 1.6, 3.75, 2.95, fill=WHITE, line=BORDER, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04)
    rect(s, cx, 1.6, 3.75, 0.5, fill=color, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.12)
    text(s, cx, 1.7, 3.75, 0.3, title, size=12, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    bullets(s, cx + 0.25, 2.3, 3.3, 1.7, items, size=13, gap=6, marker_color=color)
    text(s, cx + 0.25, 4.02, 3.3, 0.4, METRICS[title], size=10.5, color=color, bold=True)
    cx += 4.05

rect(s, 0.7, 4.85, 11.93, 1.75, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.05)
text(s, 1.0, 4.98, 11.3, 0.3, "ЖИЗНЕННЫЙ ЦИКЛ ВЕНДОРА", size=11, color=GRAY, bold=True)
statuses = [("draft", "Черновик"), ("review", "На проверке"), ("active", "Активен"),
            ("suspended", "Приостановлен"), ("deprecated", "Вывод"), ("archived", "Архив")]
sx = 1.0
for code, label in statuses:
    chip(s, sx, 5.4, 1.72, 0.52, label, NAVY, size=11)
    sx += 1.86
text(s, 1.0, 6.05, 11.2, 0.35,
     "Каждый переход фиксируется в vendor_status_history: кто, когда и почему изменил статус",
     size=12, color=GRAY)
footer(s, 3)
notes(s, "Платформа — посредник между поставщиками API и приложениями. Вендор публикует API, "
         "платформа ведёт каталог, оформляет подписки, выдаёт ключи и считает квоты. "
         "Ключевые процессы: онбординг и аккредитация, публикация, подписка, учёт потребления, "
         "приостановка и архивирование. Пользователи: менеджер вендоров, поддержка, биллинг, "
         "аналитик, аудитор.")

# ---------------------------------------------------------------------------
# 4. ER-диаграмма
# ---------------------------------------------------------------------------
s = slide()
header(s, "03", "Сущности и ER-диаграмма", "18 сущностей · связи 1:N и две связи M:N")
add_image_fit(s, DIAG / "er-conceptual.png", 0.45, 1.42, 12.45, 5.15)
text(s, 0.7, 6.62, 11.9, 0.3,
     "M:N: vendor_managers (вендоры ↔ менеджеры) и subscriptions (приложения ↔ тарифные планы)",
     size=11, color=GRAY)
footer(s, 4)
notes(s, "Выделено 18 сущностей: три справочника — роли, статусы вендора, метрики квот. "
         "Центр — вендор: продукты, эндпоинты, планы, квоты. Две связи многие-ко-многим: "
         "менеджеры через vendor_managers, приложения и планы через subscriptions, у которой "
         "есть собственные атрибуты — статус и даты.")

# ---------------------------------------------------------------------------
# 5. Реляционная модель
# ---------------------------------------------------------------------------
s = slide()
header(s, "04", "Реляционная модель", "ER-диаграмма преобразована в 18 отношений с внешними ключами")
add_image_fit(s, DIAG / "schema-physical.png", 0.35, 1.4, 12.6, 4.9)
items = [
    "Суррогатные PK + составной ключ в vendor_managers",
    "M:N → промежуточные таблицы с атрибутами связи",
    "UNIQUE запрещает дубли: код вендора, e-mail, хеш ключа",
    "23 связи ON DELETE RESTRICT / CASCADE / SET NULL",
]
bullets(s, 0.75, 6.35, 11.9, 0.65, items, size=11, gap=0)
footer(s, 5)
notes(s, "ER-диаграмма преобразована в 18 отношений. Первичные ключи суррогатные, кроме "
         "составного в vendor_managers. Внешние ключи заданы везде, где есть связь. "
         "Уникальные индексы запрещают дубли.")

# ---------------------------------------------------------------------------
# 6. 3НФ
# ---------------------------------------------------------------------------
s = slide()
header(s, "05", "Приведение к третьей нормальной форме", "Устранены транзитивные зависимости и многозначные атрибуты")

rect(s, 0.7, 1.6, 5.2, 2.55, fill=RGBColor(0xFD, 0xF5, 0xF5), line=RGBColor(0xE8, 0xC4, 0xC4),
     shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04)
text(s, 1.0, 1.72, 4.6, 0.3, "БЫЛО (наивная модель)", size=11, color=RED, bold=True)
code_box(s, 0.95, 2.1, 4.7, 1.85,
         "api_products(\n  product_id, code, name,\n  vendor_id, vendor_name,\n"
         "  vendor_country, vendor_status,\n  endpoints_list, plans_list\n)\n\n"
         "quota_usage(..., monthly_limit,\n            used_value)", size=10)

rect(s, 6.95, 1.6, 5.68, 2.55, fill=RGBColor(0xF2, 0xF9, 0xF5), line=RGBColor(0xC6, 0xE0, 0xD2),
     shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04)
text(s, 7.2, 1.72, 5.1, 0.3, "СТАЛО (3НФ)", size=11, color=GREEN, bold=True)
code_box(s, 7.2, 2.1, 5.2, 1.85,
         "vendors(vendor_id, code, name,\n        country_code, current_status_id)\n"
         "api_products(product_id, vendor_id,\n             code, name, version)\n"
         "plan_quotas(quota_id, plan_id,\n            metric_id, limit_value)\n"
         "quota_usage(usage_id, subscription_id,\n            quota_id, used_value)", size=10)

rect(s, 6.15, 2.5, 0.6, 0.6, fill=ORANGE, shape=MSO_SHAPE.RIGHT_ARROW)
text(s, 6.15, 3.2, 0.6, 0.3, "3НФ", size=10, color=ORANGE, bold=True, align=PP_ALIGN.CENTER)

problems = [
    ("Аномалия обновления", "переименование вендора = правка всех его продуктов"),
    ("Аномалия вставки", "нельзя завести вендора без продукта"),
    ("Аномалия удаления", "удалив продукт, теряем данные вендора"),
    ("Дублирование лимита", "лимит хранился в каждой строке факта"),
]
ty = 4.45
for title, desc in problems:
    rect(s, 0.7, ty + 0.07, 0.14, 0.14, fill=ORANGE)
    text(s, 1.0, ty, 4.4, 0.3, title, size=12, color=NAVY, bold=True)
    text(s, 4.0, ty + 0.02, 8.5, 0.3, "— " + desc, size=12, color=GRAY)
    ty += 0.55

text(s, 0.7, 6.75, 11.9, 0.3,
     "1НФ: атомарные значения · 2НФ: зависимость от всего ключа · 3НФ: нет транзитивных зависимостей",
     size=11, color=GRAY, italic=True)
footer(s, 6)
notes(s, "Наивная версия хранила название и страну вендора прямо в продукте, а лимит квоты — "
         "в каждой строке факта. Это транзитивные зависимости. После нормализации данные "
         "вендора только в vendors, лимит — только в plan_quotas, факт хранит ссылки и "
         "израсходованное значение. Многозначные атрибуты вынесены в отдельные таблицы.")

# ---------------------------------------------------------------------------
# 7. Физическая модель и Дизайнер
# ---------------------------------------------------------------------------
s = slide()
header(s, "06", "Физическая модель и «Дизайнер» phpMyAdmin",
       "MySQL 8.0 · InnoDB · utf8mb4 · 23 связи между таблицами")
add_image_fit(s, SHOTS / "02-designer.png", 0.5, 1.5, 7.72, 4.83)
text(s, 0.5, 6.4, 7.72, 0.3,
     "phpMyAdmin → api_platform → «Дизайнер»: 18 таблиц и линии внешних ключей",
     size=10, color=GRAY, italic=True)

rect(s, 8.45, 1.5, 4.35, 2.28, fill=WHITE, line=BORDER,
     shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04)
text(s, 8.68, 1.62, 3.9, 0.3, "ТИПЫ ДАННЫХ", size=10.5, color=ORANGE, bold=True)
type_rows = [
    ("Идентификаторы", "INT / BIGINT UNSIGNED"),
    ("Деньги", "DECIMAL(10,2) и (10,4)"),
    ("Время", "DATETIME(3) — журнал"),
    ("Секреты", "CHAR(64): хеш SHA-256"),
    ("Справочники", "ENUM, TINYINT(1)"),
]
ty = 1.98
for label, value in type_rows:
    text(s, 8.68, ty, 1.75, 0.26, label, size=9.6, color=GRAY)
    text(s, 10.25, ty, 2.45, 0.26, value, size=9.4, color=TEXT, font=MONO)
    ty += 0.33

rect(s, 8.45, 3.95, 4.35, 1.95, fill=WHITE, line=BORDER,
     shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04)
text(s, 8.68, 4.07, 3.9, 0.3, "ЦЕЛОСТНОСТЬ", size=10.5, color=ORANGE, bold=True)
bullets(s, 8.68, 4.42, 3.95, 1.75, [
    "23 внешних ключа: RESTRICT / CASCADE",
    "CHECK: даты, цена ≥ 0, статус 100–599",
    "UNIQUE: код, e-mail, хеш ключа",
    "Индексы под отчёты: (api_key_id, requested_at)",
], size=9.6, gap=5)
text(s, 8.45, 6.08, 4.35, 0.4,
     "18 таблиц · 23 связи · скрипт идемпотентен",
     size=9.4, color=GRAY, italic=True)
footer(s, 7)
notes(s, "Физическая модель создана в MySQL 8.0, InnoDB, utf8mb4. Слева — скриншот «Дизайнера» " +
         "phpMyAdmin: таблицы и линии внешних ключей. Суррогатные ключи INT UNSIGNED, деньги — " +
         "DECIMAL, время — DATETIME(3), хеши ключей — CHAR(64). CHECK, UNIQUE и 23 внешних ключа " +
         "обеспечивают целостность.")

# ---------------------------------------------------------------------------
# 8. База данных в phpMyAdmin
# ---------------------------------------------------------------------------
s = slide()
header(s, "07", "База данных в phpMyAdmin",
       "18 таблиц · 7 представлений · 2 триггера · 75 оповещений о квотах")
add_image_fit(s, SHOTS / "01-databases.png", 0.5, 1.5, 7.7, 4.81)
text(s, 0.5, 6.4, 7.7, 0.3,
     "Структура базы: 18 таблиц InnoDB · 900 строк в журнале request_logs",
     size=10, color=GRAY, italic=True)

add_image_fit(s, SHOTS / "06-triggers.png", 8.45, 1.5, 4.35, 2.72)
text(s, 8.45, 4.3, 4.35, 0.3,
     "Триггеры квот: AFTER INSERT / UPDATE → 75 оповещений",
     size=10, color=GRAY, italic=True)

rect(s, 8.45, 4.72, 4.35, 1.78, fill=LIGHT,
     shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04)
text(s, 8.7, 4.84, 3.9, 0.3, "ЧТО ВНУТРИ БАЗЫ", size=10.5, color=ORANGE, bold=True)
bullets(s, 8.7, 5.18, 3.9, 1.2, [
    "18 таблиц, 23 связи, 900 вызовов",
    "7 представлений и 2 триггера",
    "Импорт: sql/99_all_in_one.sql",
    "6 ролей доступа — на слайде 12",
], size=9.6, gap=5)
footer(s, 8)
notes(s, "Это сама база: список таблиц с числом строк и объёмом, представления и триггеры. " +
         "Данные загружены скриптом, триггеры сразу сформировали 75 оповещений о квотах. " +
         "Весь проект разворачивается одним файлом 99_all_in_one.sql.")

# ---------------------------------------------------------------------------
# 9. SQL: создание таблиц
# ---------------------------------------------------------------------------
s = slide()
header(s, "08", "SQL-код создания таблиц", "Фрагмент DDL: таблица вендоров — корень жизненного цикла")

code_box(s, 0.5, 1.5, 7.5, 4.05, """CREATE TABLE vendors (
    vendor_id         INT UNSIGNED     NOT NULL AUTO_INCREMENT,
    code              VARCHAR(32)      NOT NULL,
    name              VARCHAR(120)     NOT NULL,
    country_code      CHAR(2)          NOT NULL,
    contact_email     VARCHAR(120)     NOT NULL,
    current_status_id TINYINT UNSIGNED NOT NULL,
    onboarded_at      DATE             NULL,
    created_at        DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP
                                       ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (vendor_id),
    UNIQUE KEY uq_vendors_code (code),
    UNIQUE KEY uq_vendors_contact_email (contact_email),
    CONSTRAINT fk_vendors_status FOREIGN KEY (current_status_id)
        REFERENCES vendor_statuses (status_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;""", size=9.3, title="01_schema.sql")

add_image_fit(s, SHOTS / "03-table-structure.png", 8.25, 1.5, 4.85, 3.03)
text(s, 8.25, 4.6, 4.7, 0.5,
     "Та же таблица в phpMyAdmin: 9 полей, 4 индекса, 1 внешний ключ",
     size=9.5, color=GRAY, italic=True)

bullets(s, 8.25, 5.12, 4.7, 1.65, [
    "PRIMARY KEY — суррогатный ключ",
    "UNIQUE — код и e-mail вендора",
    "FOREIGN KEY → vendor_statuses, ON DELETE RESTRICT",
    "NOT NULL + CHECK + AUTO_INCREMENT",
], size=9.6, gap=5)
text(s, 0.5, 5.68, 7.5, 0.3,
     "18 таблиц · 23 связи · CHECK, UNIQUE, индексы · MySQL 8 и MariaDB 10.6+",
     size=9.5, color=GRAY, italic=True)
text(s, 0.5, 6.0, 7.5, 0.3,
     "Порядок импорта: 01_schema → 02_triggers → 03_seed → 04_views",
     size=9.5, color=GRAY, italic=True)
footer(s, 9)
notes(s, "Вот ключевой фрагмент DDL: первичный ключ, два уникальных индекса, внешний ключ на " +
         "справочник статусов с ON DELETE RESTRICT. Рядом — та же таблица в phpMyAdmin: " +
         "9 полей, 4 индекса. Всего в схеме 18 таблиц, скрипт идемпотентен: DROP + CREATE.")

# ---------------------------------------------------------------------------
# 10. Запросы
# ---------------------------------------------------------------------------
s = slide()
header(s, "09", "SQL-запросы и результаты",
       "Простой SELECT, агрегатный запрос и JOIN — с реальным выполнением")

code_box(s, 0.5, 1.45, 4.1, 1.62, """SELECT v.code, v.name, v.country_code,
       vs.name AS status_name, v.onboarded_at
FROM vendors v
JOIN vendor_statuses vs
     ON vs.status_id = v.current_status_id
WHERE vs.code = 'active'
ORDER BY v.name;""", size=8.4, title="Q1 · простой SELECT")

code_box(s, 0.5, 3.18, 4.1, 2.05, """SELECT v.name AS vendor_name,
       COUNT(DISTINCT s.subscription_id) AS subs
FROM vendors v
LEFT JOIN api_products p ON p.vendor_id = v.vendor_id
LEFT JOIN plans pl ON pl.product_id = p.product_id
LEFT JOIN subscriptions s ON s.plan_id = pl.plan_id
       AND s.status = 'active'
GROUP BY v.vendor_id, v.name
ORDER BY subs DESC;""", size=7.6, title="Q5 · агрегатный (GROUP BY)")

text(s, 0.5, 5.35, 4.15, 0.28, "Q6 · JOIN СЕМИ ТАБЛИЦ → НА СКРИНШОТЕ", size=9.8, color=ORANGE, bold=True)
rect(s, 0.5, 5.65, 4.15, 1.05, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04)
text(s, 0.72, 5.78, 3.72, 0.9,
     "16 фактов расхода по 12 подпискам выше 90 % лимита, из них 12 — за 100 %.",
     size=10, color=TEXT, spacing=1.05)

add_image_fit(s, SHOTS / "04-query-result.png", 4.85, 1.5, 8.3, 5.19)
text(s, 4.85, 6.74, 8.3, 0.25,
     "Результат выполнения Q6 в phpMyAdmin: 16 строк, превышение лимита выделено",
     size=9, color=GRAY, italic=True)
footer(s, 10)
notes(s, "Реализовано 15 запросов трёх типов: простой SELECT с фильтром, агрегатный с GROUP BY " +
         "и JOIN семи таблиц. На скриншоте — реальное выполнение Q6: 16 фактов расхода по " +
         "12 подпискам выше 90 % лимита, 12 из них уже за 100 %. Это готовый список для " +
         "биллинга и поддержки.")

# ---------------------------------------------------------------------------
# 11. Представления
# ---------------------------------------------------------------------------
s = slide()
header(s, "10", "Представления (Views)",
       "7 представлений: сложные соединения и разграничение прав")

view_list = [
    ("v_vendor_directory", ORANGE),
    ("v_product_catalog", GREEN),
    ("v_active_subscriptions", PURPLE),
    ("v_quota_status", RED),
    ("v_quota_breaches", RED),
    ("v_endpoint_performance", GREEN),
    ("v_vendor_lifecycle", NAVY_LIGHT),
]
ty = 1.6
for name, color in view_list:
    rect(s, 0.5, ty, 0.1, 0.34, fill=color)
    text(s, 0.72, ty + 0.03, 4.4, 0.3, name, size=10.2, color=NAVY, bold=True, font=MONO)
    ty += 0.42

code_box(s, 0.5, 4.95, 4.85, 1.35, """SELECT app_name, product_name, usage_pct, quota_state
FROM v_quota_status
ORDER BY usage_pct DESC LIMIT 10;""", size=8.6, title="Пример использования")

text(s, 0.5, 6.42, 4.85, 0.35, "40 превышений квот видно сразу", size=11, color=GREEN, bold=True)

add_image_fit(s, SHOTS / "05-view-browse.png", 5.45, 1.5, 7.55, 4.72)
text(s, 5.45, 6.32, 7.55, 0.3,
     "Просмотр v_quota_status: 126 строк, «светофор» состояния квоты",
     size=9.5, color=GRAY, italic=True)
text(s, 5.45, 6.6, 7.55, 0.3,
     "SQL SECURITY DEFINER: аналитик читает v_*, но не базовые таблицы",
     size=9.5, color=GRAY)
footer(s, 11)
notes(s, "Создано семь представлений. v_quota_status соединяет факт расхода с лимитом плана и " +
         "сразу отдаёт остаток, процент и светофор: 40 превышений, 35 предупреждений, 51 в норме. " +
         "Аналитику не нужно писать пять соединений, а права выдаются только на представление.")

# ---------------------------------------------------------------------------
# 12. Права доступа
# ---------------------------------------------------------------------------
s = slide()
header(s, "11", "Распределение прав доступа", "6 ролей БД · принцип минимальных привилегий")

data = [
    ["Роль", "Вендоры / каталог", "Ключи", "Квоты / биллинг", "Отчёты"],
    ["api_admin", "полный доступ", "полный", "полный", "всё"],
    ["api_catalog_manager", "SELECT + INSERT/UPDATE/DELETE", "чтение", "чтение", "всё"],
    ["api_support", "чтение", "UPDATE отдельных колонок", "UPDATE is_resolved", "всё"],
    ["api_billing", "чтение", "—", "SELECT + UPDATE тарифов", "всё"],
    ["api_analyst", "—", "—", "—", "только v_*"],
    ["api_auditor", "чтение журналов", "—", "—", "журналы без IP"],
]
tx, ty = 0.7, 1.62
widths = [2.35, 3.2, 2.3, 2.75, 1.6]
for i, row in enumerate(data):
    for j, cell in enumerate(row):
        x = tx + sum(widths[:j])
        fill = NAVY if i == 0 else (WHITE if i % 2 else LIGHT)
        rect(s, x, ty, widths[j], 0.5, fill=fill, line=BORDER if i else None)
        text(s, x + 0.1, ty + 0.12, widths[j] - 0.14, 0.35, cell, size=9.5 if i else 10,
             color=WHITE if i == 0 else TEXT, bold=(i == 0))
    ty += 0.5

code_box(s, 0.7, 5.35, 6.4, 1.55, """GRANT SELECT ON api_platform.* TO 'api_support';
GRANT UPDATE (is_active, revoked_at, last_used_at, expires_at)
    ON api_platform.api_keys TO 'api_support';
GRANT SELECT ON api_platform.v_quota_status TO 'api_analyst';""", size=9.5, title="Пример: минимум привилегий")

text(s, 7.45, 5.4, 5.2, 0.35, "КОНТРОЛЬ", size=11, color=ORANGE, bold=True)
bullets(s, 7.45, 5.78, 5.15, 1.5, [
    "SHOW GRANTS FOR 'api_support'@'localhost';",
    "api_analyst: api_keys → access denied",
    "api_support: не может удалить вендора",
], size=10.5, gap=5)
footer(s, 12)
notes(s, "Выделено шесть ролей. Администратор имеет полный доступ; менеджер вендоров пишет " +
         "только в каталог; поддержка получает UPDATE на отдельные колонки ключей — может " +
         "отозвать ключ, но не подменить хеш; биллинг видит тарифы и квоты, но не ключи; " +
         "аналитик — только представления; аудитор — журналы без IP.")

# ---------------------------------------------------------------------------
# 13. Итоги
# ---------------------------------------------------------------------------
s = slide()
rect(s, 0, 0, 13.333, 0.08, fill=NAVY)
text(s, 0.7, 0.35, 1.2, 0.4, "12", size=13, color=ORANGE, bold=True)
text(s, 1.35, 0.32, 11.3, 0.6, "Итоги и развитие", size=27, color=NAVY, bold=True)

done = [
    ("Анализ", "предметная область, 18 сущностей, требования"),
    ("Модель", "ER-диаграмма, реляционная модель, 3НФ"),
    ("Физика", "MySQL 8.0, 18 таблиц, 23 связи, CHECK"),
    ("SQL", "15 запросов, 7 представлений, 2 триггера"),
    ("Права", "6 ролей, колоночные привилегии, DEFINER-views"),
    ("Проверка", "270 операторов, 15 запросов, 75 оповещений"),
]
ty = 1.35
for title, desc in done:
    rect(s, 0.7, ty, 0.12, 0.5, fill=GREEN)
    text(s, 0.95, ty + 0.02, 2.0, 0.4, title, size=13, color=NAVY, bold=True)
    text(s, 3.0, ty + 0.05, 4.4, 0.4, desc, size=12, color=GRAY)
    ty += 0.66

rect(s, 7.9, 1.35, 4.73, 4.6, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.04)
text(s, 8.15, 1.5, 4.2, 0.3, "ДАЛЬНЕЙШЕЕ РАЗВИТИЕ", size=11, color=ORANGE, bold=True)
bullets(s, 8.15, 1.9, 4.25, 3.9, [
    "Партиционирование журнала по месяцам",
    "ETL-пересчёт квот из журнала вызовов",
    "Модуль счетов и платежей",
    "PostgreSQL + RLS для изоляции вендоров",
    "Экспорт SLA-отчётов и дашборды",
], size=11.5, gap=10)

rect(s, 0.7, 5.55, 6.6, 0.9, fill=NAVY, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08)
text(s, 0.95, 5.72, 6.1, 0.55, "Готово к защите: SQL, отчёт, презентация", size=15, color=WHITE, bold=True)
text(s, 0.7, 6.62, 11.9, 0.32, "Спасибо за внимание! Готов ответить на вопросы.", size=13, color=GRAY)
footer(s, 13)
notes(s, "В результате разработана база из 18 таблиц в третьей нормальной форме, с семью " +
         "представлениями, двумя триггерами контроля квот, пятнадцатью запросами и шестью " +
         "ролями. Развитие: партиционирование журнала, ETL-пересчёт квот, модуль счетов. " +
         "Спасибо за внимание!")

prs.save(OUT)
print(f"OK: {OUT} ({OUT.stat().st_size // 1024} KB)")
