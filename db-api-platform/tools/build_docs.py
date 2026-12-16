#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сборка отчёта docs/Отчёт_API_платформа.docx из markdown-файлов docs/*.md.

Поддерживается: заголовки, абзацы, списки, таблицы, блоки кода,
изображения, жирный текст и `код` внутри строки.

Запуск:  python3 tools/build_docs.py
Требуется: pip install python-docx
"""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
OUT = DOCS / "Отчёт_API_платформа.docx"

NAVY = RGBColor(0x16, 0x32, 0x4F)
ACCENT = RGBColor(0xB7, 0x79, 0x1F)
GREY = RGBColor(0x5B, 0x70, 0x83)
TEXT = RGBColor(0x1B, 0x2B, 0x3A)

SECTIONS = [
    "00-plan.md",
    "01-domain-analysis.md",
    "02-er-relational.md",
    "03-normalization.md",
    "04-physical-model.md",
    "05-queries.md",
    "06-views.md",
    "07-access-rights.md",
    "08-defense.md",
    "09-testing.md",
]


# ---------------------------------------------------------------------------
# низкоуровневые помощники
# ---------------------------------------------------------------------------
def set_cell_bg(cell, color: str) -> None:
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    cell._tc.get_or_add_tcPr().append(shd)


def set_par_bg(paragraph, color: str) -> None:
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    paragraph._p.get_or_add_pPr().append(shd)


def set_paragraph_border(paragraph, color: str = "D5DFE8") -> None:
    pPr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    for side in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "4")
        el.set(qn("w:color"), color)
        borders.append(el)
    pPr.append(borders)


def add_page_number(paragraph) -> None:
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)


INLINE_RE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|\*[^*]+\*)")


def _emit(paragraph, text: str, size: float, color: RGBColor,
          bold: bool = False, italic: bool = False) -> None:
    """Добавляет текст, превращая `код` в моноширинный run."""
    for index, chunk in enumerate(re.split(r"`([^`]+)`", text)):
        if not chunk:
            continue
        is_code = index % 2 == 1
        run = paragraph.add_run(chunk)
        run.bold = bold
        run.italic = italic
        run.font.size = Pt(size - 1 if is_code else size)
        if is_code:
            run.font.name = "Consolas"
            run.font.color.rgb = RGBColor(0x2C, 0x5F, 0x6B)
        else:
            run.font.color.rgb = color


def add_inline(paragraph, text: str, size: float = 10.5, color: RGBColor = TEXT) -> None:
    for part in INLINE_RE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            _emit(paragraph, part[2:-2], size, color, bold=True)
        elif part.startswith("*") and part.endswith("*") and len(part) > 2 and not part.startswith("**"):
            _emit(paragraph, part[1:-1], size, color, italic=True)
        else:
            _emit(paragraph, part, size, color)


# ---------------------------------------------------------------------------
# markdown -> docx
# ---------------------------------------------------------------------------
def add_heading(doc, text: str, level: int) -> None:
    text = re.sub(r"`([^`]+)`", r"\1", text)
    if level == 1:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(18)
        p.paragraph_format.space_after = Pt(8)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.bold = True
        run.font.size = Pt(17)
        run.font.color.rgb = NAVY
        run.font.name = "Calibri Light"
        # тонкая линия под заголовком
        pPr = p._p.get_or_add_pPr()
        borders = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "8")
        bottom.set(qn("w:space"), "4")
        bottom.set(qn("w:color"), "B7791F")
        borders.append(bottom)
        pPr.append(borders)
    elif level == 2:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.bold = True
        run.font.size = Pt(13)
        run.font.color.rgb = NAVY
    else:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(9)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.bold = True
        run.font.size = Pt(11)
        run.font.color.rgb = RGBColor(0x2B, 0x4A, 0x63)


def add_code(doc, code: str) -> None:
    for line in code.rstrip("\n").split("\n"):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.left_indent = Cm(0.4)
        p.paragraph_format.line_spacing = 1.0
        set_par_bg(p, "F4F6F8")
        run = p.add_run(line if line.strip() else " ")
        run.font.name = "Consolas"
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor(0x1F, 0x36, 0x4A)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_image(doc, path: Path, width_in: float = 6.6, caption: str | None = None) -> None:
    if not path.exists():
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.add_run().add_picture(str(path), width=Inches(width_in))
    if caption:
        cap = doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cap.add_run(caption)
        run.italic = True
        run.font.size = Pt(8.5)
        run.font.color.rgb = GREY


def add_table(doc, rows: list[list[str]]) -> None:
    if not rows:
        return
    cols = len(rows[0])
    table = doc.add_table(rows=len(rows), cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        for j in range(cols):
            cell = table.cell(i, j)
            cell.text = ""
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_after = Pt(1)
            paragraph.paragraph_format.space_before = Pt(1)
            value = row[j] if j < len(row) else ""
            value = value.replace("<br>", " ")
            font_size = 8.3 if cols <= 7 else (7.4 if cols <= 9 else 6.9)
            add_inline(paragraph, value, size=font_size)
            if i == 0:
                set_cell_bg(cell, "E8EEF4")
                for run in paragraph.runs:
                    run.bold = True
                    run.font.color.rgb = NAVY
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def parse_md(doc: Document, path: Path) -> None:
    lines = path.read_text(encoding="utf-8").split("\n")
    buffer: list[str] = []
    i = 0
    first_h1_seen = False

    def flush_paragraph() -> None:
        nonlocal buffer
        if buffer:
            text = " ".join(buffer).strip()
            if text:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(5)
                p.paragraph_format.line_spacing = 1.12
                add_inline(p, text)
            buffer = []

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            flush_paragraph()
            i += 1
            code_lines = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            add_code(doc, "\n".join(code_lines))
            i += 1
            continue

        if stripped.startswith("|"):
            flush_paragraph()
            table_rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    table_rows.append(cells)
                i += 1
            add_table(doc, table_rows)
            continue

        if stripped.startswith("!["):
            flush_paragraph()
            m = re.match(r"!\[(.*?)\]\((.*?)\)", stripped)
            if m:
                alt, src = m.group(1), m.group(2)
                img = (path.parent / src).resolve()
                add_image(doc, img, caption=alt)
            i += 1
            continue

        if stripped.startswith("#"):
            flush_paragraph()
            level = len(stripped) - len(stripped.lstrip("#"))
            text = stripped.lstrip("#").strip()
            if level == 1 and not first_h1_seen:
                first_h1_seen = True
                add_heading(doc, text, 1)
            else:
                add_heading(doc, text, min(level, 3))
            i += 1
            continue

        if re.match(r"^\d+\.\s", stripped) or stripped.startswith(("- ", "* ")):
            flush_paragraph()
            marker = re.match(r"^(\d+\.)\s", stripped)
            text = stripped
            if marker:
                text = stripped[len(marker.group(1)):].strip()
                prefix = marker.group(1) + " "
            else:
                text = stripped[2:].strip()
                prefix = "•  "
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6)
            p.paragraph_format.first_line_indent = Cm(-0.45)
            p.paragraph_format.space_after = Pt(2)
            add_inline(p, prefix + text)
            i += 1
            continue

        if stripped.startswith(">"):
            flush_paragraph()
            text = stripped.lstrip(">").strip()
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.8)
            p.paragraph_format.space_after = Pt(4)
            set_par_bg(p, "F7F3E8")
            add_inline(p, text, size=9.5, color=RGBColor(0x5B, 0x47, 0x1F))
            i += 1
            continue

        if stripped in ("---", "***", "___"):
            flush_paragraph()
            i += 1
            continue

        if not stripped:
            flush_paragraph()
            i += 1
            continue

        buffer.append(stripped)
        i += 1

    flush_paragraph()


# ---------------------------------------------------------------------------
# титульный лист, колонтитулы, приложения
# ---------------------------------------------------------------------------
def build_title_page(doc: Document) -> None:
    for _ in range(3):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("ИТОГОВЫЙ ПРОЕКТ")
    run.font.size = Pt(12)
    run.font.color.rgb = ACCENT
    run.bold = True

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    run = p.add_run("База данных для платформы управления API,\nквотами и жизненным циклом вендоров")
    run.font.size = Pt(24)
    run.bold = True
    run.font.color.rgb = NAVY

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(10)
    run = p.add_run("Дисциплина «Основы проектирования баз данных», 3 семестр")
    run.font.size = Pt(12)
    run.font.color.rgb = GREY

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("СУБД: MySQL 8.0 / MariaDB · клиент: phpMyAdmin")
    run.font.size = Pt(11)
    run.font.color.rgb = GREY

    for _ in range(4):
        doc.add_paragraph()

    info = [
        ("Студент", "[ФИО]"),
        ("Группа", "[Группа]"),
        ("Преподаватель", "[ФИО преподавателя]"),
        ("Учебный год", "2026 / 2027"),
    ]
    table = doc.add_table(rows=len(info), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, (label, value) in enumerate(info):
        c0, c1 = table.cell(i, 0), table.cell(i, 1)
        c0.text = ""
        c1.text = ""
        r0 = c0.paragraphs[0].add_run(label)
        r0.bold = True
        r0.font.size = Pt(11)
        r0.font.color.rgb = NAVY
        r1 = c1.paragraphs[0].add_run(value)
        r1.font.size = Pt(11)
        r1.font.color.rgb = TEXT
        c0.width = Cm(5.5)
        c1.width = Cm(8.5)

    for _ in range(3):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("18 таблиц · 7 представлений · 2 триггера · 15 запросов · 6 ролей доступа")
    run.font.size = Pt(10)
    run.font.color.rgb = ACCENT

    doc.add_page_break()


def build_toc(doc: Document, titles: list[str]) -> None:
    add_heading(doc, "Содержание", 1)
    for title in titles:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run(title)
        run.font.size = Pt(10.5)
        run.font.color.rgb = TEXT
    doc.add_page_break()


def build_appendix(doc: Document) -> None:
    add_heading(doc, "Приложение А. Ключевые фрагменты DDL", 1)
    p = doc.add_paragraph()
    add_inline(p, "Полные скрипты находятся в папке `sql/`. Ниже — таблица вендоров "
                  "(корень жизненного цикла) и таблица подписок, реализующая связь M:N.")

    schema = (ROOT / "sql" / "01_schema.sql").read_text(encoding="utf-8")
    for table_name in ("vendors", "subscriptions"):
        start = schema.index(f"CREATE TABLE {table_name} (")
        end = schema.index(";", start) + 1
        add_code(doc, schema[start:end])

    add_heading(doc, "Приложение Б. Состав файлов проекта", 1)
    rows = [["Файл", "Назначение"],
            ["sql/01_schema.sql", "DDL: 18 таблиц, ключи, индексы, CHECK"],
            ["sql/02_triggers.sql", "триггеры оповещений о квотах (80 % / 100 %)"],
            ["sql/03_seed.sql", "демонстрационные данные"],
            ["sql/04_views.sql", "7 представлений"],
            ["sql/05_queries.sql", "15 запросов и DML-демонстрация"],
            ["sql/06_grants_mysql.sql", "роли и права (MySQL 8)"],
            ["sql/07_grants_mariadb.sql", "роли и права (MariaDB/XAMPP)"],
            ["sql/99_all_in_one.sql", "единый файл импорта для phpMyAdmin"],
            ["diagrams/er-conceptual.png", "ER-диаграмма"],
            ["diagrams/schema-physical.png", "физическая модель"],
            ["diagrams/er.mmd", "ER-диаграмма Mermaid"],
            ["tools/*.py", "генераторы данных, диаграмм, отчёта и проверки"],
            ["docs/*.md", "документация по этапам проекта"],
            ["docs/screenshots/*.png", "снимки интерфейса phpMyAdmin"]]
    add_table(doc, rows)

    add_heading(doc, "Приложение В. Интерфейс phpMyAdmin", 1)
    p = doc.add_paragraph()
    add_inline(p, "Снимки собраны из тех же данных, что загружают скрипты проекта: те же "
                  "18 таблиц, те же 900 строк журнала, тот же запрос Q6. На защите покажите "
                  "собственные скриншоты из phpMyAdmin — числа на них должны совпадать с этими.")

    shots = [
        ("01-databases.png", "Рис. В.1. Структура базы api_platform: 18 таблиц, 7 представлений, 2 триггера"),
        ("02-designer.png", "Рис. В.2. «Дизайнер»: таблицы и линии связей внешних ключей"),
        ("03-table-structure.png", "Рис. В.3. Структура таблицы vendors: поля, типы, индексы, внешний ключ"),
        ("04-query-result.png", "Рис. В.4. Выполнение запроса Q6: 16 строк, превышение лимита выделено"),
        ("05-view-browse.png", "Рис. В.5. Просмотр представления v_quota_status: 126 строк"),
        ("06-triggers.png", "Рис. В.6. Триггеры квот и результат их срабатывания: 75 оповещений"),
    ]
    for filename, caption in shots:
        add_image(doc, ROOT / "docs" / "screenshots" / filename, width_in=6.5, caption=caption)


def main() -> None:
    doc = Document()

    # базовые стили
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)
    style.font.color.rgb = TEXT

    section = doc.sections[0]
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(1.8)
    section.right_margin = Cm(1.5)

    # колонтитулы
    header = section.header.paragraphs[0]
    header.text = "База данных для платформы управления API, квотами и жизненным циклом вендоров"
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for run in header.runs:
        run.font.size = Pt(8)
        run.font.color.rgb = GREY

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer.add_run("— ")
    run.font.size = Pt(9)
    add_page_number(footer)
    run2 = footer.add_run(" —")
    run2.font.size = Pt(9)

    # титул
    build_title_page(doc)

    # содержание (заголовки H1 из файлов)
    titles = []
    for filename in SECTIONS:
        text = (DOCS / filename).read_text(encoding="utf-8")
        for line in text.split("\n"):
            if line.startswith("# "):
                titles.append(line[2:].strip())
                break
    build_toc(doc, titles + ["Приложение А. Ключевые фрагменты DDL",
                             "Приложение Б. Состав файлов проекта",
                             "Приложение В. Интерфейс phpMyAdmin"])

    for filename in SECTIONS:
        parse_md(doc, DOCS / filename)
        doc.add_page_break()

    build_appendix(doc)

    doc.save(OUT)
    print(f"OK: {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
