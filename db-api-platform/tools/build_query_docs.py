#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генерация документации по запросам и представлениям на основе
фактических результатов (tools/expected_results.json).

Создаёт:
  docs/05-queries.md — 15 запросов с результатами;
  docs/06-views.md   — 7 представлений с описанием и результатами.

Запуск:  python3 tools/test_sqlite.py && python3 tools/build_query_docs.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQL = ROOT / "sql"
DOCS = ROOT / "docs"
DATA = json.loads((ROOT / "tools" / "expected_results.json").read_text(encoding="utf-8"))

QUERY_TITLES = {
    "Q1": "Действующие вендоры (простая выборка, WHERE, ORDER BY)",
    "Q2": "Каталог API с числом эндпоинтов (JOIN + LEFT JOIN + GROUP BY)",
    "Q3": "Топ-5 продуктов по числу вызовов (агрегация по журналу)",
    "Q4": "Подписки по статусам и MRR (GROUP BY + HAVING)",
    "Q5": "Все вендоры и их активные подписки (LEFT JOIN, включая нули)",
    "Q6": "Квоты декабря 2026: расход выше 90 % лимита",
    "Q7": "Ключи действующих подписок (соединение трёх таблиц)",
    "Q8": "Нагрузка по дням декабря (DATE + GROUP BY + CASE)",
    "Q9": "История жизненного цикла вендоров (два JOIN на справочник)",
    "Q10": "Вендоры с приостановками и архивированием (EXISTS)",
    "Q11": "Продукты без вызовов (NOT EXISTS)",
    "Q12": "Эндпоинты с ошибками (HAVING + LIMIT)",
    "Q13": "Два самых популярных продукта каждого вендора (оконная функция)",
    "Q14": "Сверка агрегата квоты с журналом вызовов",
    "Q15": "MRR по вендорам (JOIN + агрегация)",
}

VIEW_DESCRIPTIONS = {
    "v_vendor_directory": "Справочник вендоров: статус, число продуктов и публичных продуктов, "
                          "число активных подписок, менеджеры одной строкой.",
    "v_product_catalog": "Каталог API: продукт, вендор и его статус, число эндпоинтов, "
                         "число активных планов, минимальная цена.",
    "v_active_subscriptions": "Действующие подписки (active и trial) с приложением, вендором, "
                              "продуктом, планом, ценой и числом активных ключей.",
    "v_quota_status": "Состояние квот: лимит, расход, остаток, процент и светофор "
                      "(ok / warning / exceeded).",
    "v_quota_breaches": "Только превышения квот — рабочий список для биллинга и поддержки.",
    "v_endpoint_performance": "Качество эндпоинтов за последние 30 дней журнала: вызовы, "
                              "средняя и максимальная задержка, доля ошибок, трафик.",
    "v_vendor_lifecycle": "Жизненный цикл вендора: текущий статус, дата последнего перехода, "
                          "сколько дней в статусе, кто и почему перевёл.",
}


def md_cell(value) -> str:
    if value is None:
        return "NULL"
    text = str(value)
    if len(text) > 38:
        text = text[:36] + "…"
    return text.replace("|", "\\|").replace("\n", " ")


def md_table(columns, rows) -> str:
    out = ["| " + " | ".join(columns) + " |",
           "|" + "|".join(["---"] * len(columns)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(md_cell(v) for v in row) + " |")
    return "\n".join(out)


def split_sql_blocks(text: str):
    """Возвращает список (заголовок, тело) для блоков запросов Qn."""
    pattern = re.compile(
        r"(?ms)^-- =+\s*\n--\s*(Q\d+)\.(.*?)\n-- =+\s*\n(.*?)(?=^-- =+|\Z)"
    )
    return [(m.group(1), re.sub(r"\s+", " ", m.group(2)).strip(), m.group(3).strip())
            for m in pattern.finditer(text)]


def build_queries_doc():
    text = (SQL / "05_queries.sql").read_text(encoding="utf-8")
    lines = [
        "# 5. SQL-запросы и результаты выполнения",
        "",
        "Все запросы выполнены на демонстрационной базе (`sql/03_seed.sql`).",
        "Ниже приведены текст запроса и **фактический результат** (первые строки; полное",
        "число строк указано в подписи). Файл для запуска — `sql/05_queries.sql`.",
        "",
        "> Демо-данные детерминированы, поэтому у вас должны получиться те же числа.",
        "> Если сервер MySQL вернул другое количество строк — проверьте, что импортирован",
        "> именно `sql/99_all_in_one.sql` (с тем же набором данных).",
        "",
        "## Сводка",
        "",
        "| № | Назначение | Строк в результате |",
        "|---|---|---:|",
    ]
    blocks = split_sql_blocks(text)
    for qid, title, _ in blocks:
        if qid not in DATA["queries"]:
            continue
        lines.append(f"| {qid} | {QUERY_TITLES.get(qid, title)} | {DATA['queries'][qid]['row_count']} |")

    for qid, title, body in blocks:
        if qid not in DATA["queries"]:
            continue
        data = DATA["queries"][qid]
        lines += ["", f"## {qid}. {QUERY_TITLES.get(qid, title)}", "",
                  "```sql", body.rstrip(), "```", "",
                  f"**Результат:** {data['row_count']} строк(и)."]
        if data["row_count"]:
            lines += ["", md_table(data["columns"], data["rows"]),
                      "", f"*Показаны первые {len(data['rows'])} строк(и).*"]
        else:
            lines += ["", "*Запрос не вернул строк на демонстрационных данных.*"]

    lines += [
        "",
        "## Q16. Демонстрация DML: регистрация вендора и смена статуса",
        "",
        "Запрос выполняется в транзакции и **завершается `ROLLBACK`**, поэтому демо-данные",
        "не меняются. Проверка в конце возвращает 0 строк — транзакция действительно",
        "откатилась.",
        "",
        "```sql",
        "START TRANSACTION;",
        "",
        "INSERT INTO vendors (code, name, legal_name, country_code, website, contact_email,",
        "                     current_status_id, onboarded_at)",
        "VALUES ('DEMOVND', 'Demo Vendor Oy', 'Demo Vendor Oy', 'FI', 'https://demo.example',",
        "        'onboarding@demo.example',",
        "        (SELECT status_id FROM vendor_statuses WHERE code = 'draft'), CURRENT_DATE);",
        "",
        "SET @new_vendor_id = LAST_INSERT_ID();",
        "",
        "INSERT INTO vendor_status_history (vendor_id, from_status_id, to_status_id, changed_by, reason)",
        "VALUES (@new_vendor_id,",
        "        (SELECT status_id FROM vendor_statuses WHERE code = 'draft'),",
        "        (SELECT status_id FROM vendor_statuses WHERE code = 'review'),",
        "        2, 'Документы поданы на аккредитацию');",
        "",
        "UPDATE vendors",
        "   SET current_status_id = (SELECT status_id FROM vendor_statuses WHERE code = 'review')",
        " WHERE vendor_id = @new_vendor_id;",
        "",
        "ROLLBACK;",
        "```",
        "",
        "## Как выполнить в phpMyAdmin",
        "",
        "1. Выберите базу `api_platform` в левом дереве.",
        "2. Вкладка **SQL** → вставьте запрос → **«Вперёд»**.",
        "3. Для скриншота слайда 9 удобно выполнить Q6 или Q3 — результат наглядный,",
        "   а сам запрос остаётся виден в верхней части страницы.",
        "",
    ]
    (DOCS / "05-queries.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"OK: {DOCS / '05-queries.md'}")


def build_views_doc():
    views_sql = (SQL / "04_views.sql").read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^-- -{10,}\s*$", views_sql)
    lines = [
        "# 6. Представления (Views)",
        "",
        "Представления создаются файлом `sql/04_views.sql` и объявлены с",
        "`SQL SECURITY DEFINER`: они выполняются с правами владельца, поэтому роли",
        "`api_analyst` достаточно прав только на представления, без доступа к таблицам.",
        "",
        "| Представление | Назначение | Строк |",
        "|---|---|---:|",
    ]
    for name in VIEW_DESCRIPTIONS:
        info = DATA["views"].get(name, {})
        lines.append(f"| `{name}` | {VIEW_DESCRIPTIONS[name]} | {info.get('row_count', '—')} |")

    lines += ["", "## Примеры использования", ""]
    for name, description in VIEW_DESCRIPTIONS.items():
        info = DATA["views"].get(name, {})
        lines += [f"### `{name}`", "", description, ""]
        if info.get("columns"):
            lines += ["```sql", f"SELECT * FROM {name} LIMIT 5;", "```", "",
                      md_table(info["columns"], info["rows"]), "",
                      f"*Всего строк в представлении: {info['row_count']}.*", ""]

    lines += [
        "## Практическая польза",
        "",
        "- **Скрывают сложность.** `v_quota_status` заменяет соединение шести таблиц одной",
        "  строкой в запросе — аналитик пишет `SELECT * FROM v_quota_status`.",
        "- **Дают единый источник расчёта.** Процент расхода и «светофор» считаются",
        "  в одном месте, поэтому дашборд и биллинг не расходятся.",
        "- **Упрощают права.** Можно выдать доступ к отчёту, не открывая таблицы",
        "  с ключами и журналами.",
        "- **Упрощают поддержку.** Изменение формулы (например, другой порог warning)",
        "  выполняется в одном `CREATE OR REPLACE VIEW`, прикладной код не меняется.",
        "",
        "## Ограничения и замечания",
        "",
        "- Представление с `GROUP BY` работает как виртуальная таблица: на очень больших",
        "  объёмах `v_endpoint_performance` лучше материализовать (summary-таблица по cron).",
        "- `CREATE OR REPLACE VIEW` в MySQL не позволяет менять состав колонок местами;",
        "  в скрипте сначала выполняется `DROP VIEW IF EXISTS`, затем создание заново.",
        "- Права на представления выдаются ролям в файле `06_grants_mysql.sql`.",
        "",
    ]
    (DOCS / "06-views.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"OK: {DOCS / '06-views.md'}")


if __name__ == "__main__":
    DOCS.mkdir(exist_ok=True)
    build_queries_doc()
    build_views_doc()
