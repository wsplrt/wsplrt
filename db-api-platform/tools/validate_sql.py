#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Статическая проверка SQL проекта.

1. Синтаксис всех операторов (sqlglot, диалект MySQL 8).
2. Semantic-проверка триггеров: таблицы/колонки NEW/OLD и INSERT существуют
   в схеме 01_schema.sql (sqlglot не разбирает CREATE TRIGGER, поэтому
   тело триггера проверяется как отдельный INSERT ... SELECT).
3. Проверка, что все объекты, упомянутые в GRANT, существуют в схеме.

Запуск:  python3 tools/validate_sql.py
Требуется: pip install sqlglot
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

ROOT = Path(__file__).resolve().parent.parent
SQL = ROOT / "sql"

FILES = [
    "01_schema.sql", "02_triggers.sql", "03_seed.sql", "04_views.sql",
    "05_queries.sql", "06_grants_mysql.sql", "07_grants_mariadb.sql",
    "99_all_in_one.sql",
]

SKIP_PREFIXES = (
    "SET ", "USE ", "START TRANSACTION", "ROLLBACK", "FLUSH ",
    "SHOW ", "COMMIT", "DELIMITER", "CREATE DATABASE", "DROP DATABASE",
)


def split_statements(sql: str) -> list[str]:
    statements, buf = [], []
    in_single = in_double = in_line_comment = False
    delimiter = ";"
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        if in_line_comment:
            buf.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue
        if not in_single and not in_double and ch == "-" and nxt == "-":
            in_line_comment = True
            buf.append(ch)
            i += 1
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
            i += 1
            continue
        if ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
            i += 1
            continue
        if not in_single and not in_double:
            m = re.match(r"(?i)^delimiter\s+(\S+)", sql[i:])
            if m and (i == 0 or sql[i - 1] == "\n"):
                buf = []
                delimiter = m.group(1)
                i += len(m.group(0))
                continue
            if sql.startswith(delimiter, i):
                stmt = "".join(buf).strip()
                if stmt:
                    statements.append(stmt)
                buf = []
                i += len(delimiter)
                continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def strip_comments(stmt: str) -> str:
    return re.sub(r"(?m)^\s*--.*$", "", stmt).strip()


def load_schema() -> dict[str, set[str]]:
    schema: dict[str, set[str]] = {}
    for stmt in split_statements((SQL / "01_schema.sql").read_text(encoding="utf-8")):
        body = strip_comments(stmt)
        if not body.upper().startswith("CREATE TABLE"):
            continue
        parsed = sqlglot.parse_one(body, read="mysql")
        table = parsed.this.this.name
        columns = {c.this.name for c in parsed.find_all(exp.ColumnDef)}
        schema[table] = columns
    return schema


def load_views() -> dict[str, set[str]]:
    views: dict[str, set[str]] = {}
    for stmt in split_statements((SQL / "04_views.sql").read_text(encoding="utf-8")):
        body = strip_comments(stmt)
        if "CREATE" not in body.upper() or "VIEW" not in body.upper():
            continue
        parsed = sqlglot.parse_one(body, read="mysql")
        name = parsed.this.this.name
        views[name] = set(parsed.named_selects)
    return views


def resolve_sources(select: exp.Select, schema, views) -> dict[str, set[str]]:
    """alias -> множество колонок для всех источников SELECT."""
    sources: dict[str, set[str]] = {}

    def add(node):
        if isinstance(node, exp.Table):
            name = node.name
            alias = node.alias or name
            cols = schema.get(name) or views.get(name)
            if cols is not None:
                sources[alias] = cols
        elif isinstance(node, exp.Subquery):
            inner = node.this
            if isinstance(inner, exp.Select):
                alias = node.alias
                sources[alias] = set(inner.named_selects)

    from_ = select.args.get("from_")
    if from_:
        add(from_.this)
    for join in select.args.get("joins") or []:
        add(join.this)
    return sources


def check_columns(query: exp.Expression, schema, views, label: str, errors: list[str],
                  trigger_ctx: dict[str, set[str]] | None = None) -> None:
    """Проверяет ссылки на колонки в пределах каждого SELECT."""
    for select in query.find_all(exp.Select):
        sources = resolve_sources(select, schema, views)
        if trigger_ctx:
            sources.update(trigger_ctx)
        aliases = set(select.named_selects)
        for column in select.find_all(exp.Column):
            # пропускаем колонки вложенных SELECT — они проверяются отдельно
            parent = column.find_ancestor(exp.Select)
            if parent is not select:
                continue
            name = column.name
            table = column.table
            table_lc = (table or "").lower()
            if table_lc in ("new", "old"):
                allowed = (trigger_ctx or {}).get(table_lc)
                if allowed is not None and name not in allowed:
                    errors.append(f"{label}: {table.upper()}.{name} — нет такой колонки")
                continue
            if table:
                if table in sources:
                    if name not in sources[table] and name != "*":
                        errors.append(f"{label}: {table}.{name} — нет такой колонки в источнике")
                # неизвестный алиас (например, вложенный подзапрос) — пропускаем
                continue
            if not sources:
                continue
            if name not in aliases and not any(name in cols for cols in sources.values()):
                errors.append(f"{label}: колонка {name} не найдена ни в одном источнике "
                              f"({', '.join(sorted(sources))})")


def check_trigger(body: str, schema, views, errors: list[str], name: str) -> None:
    match = re.search(r"(?is)AFTER\s+(INSERT|UPDATE)\s+ON\s+(\w+)\s+FOR\s+EACH\s+ROW\s+(.*)$", body)
    if not match:
        errors.append(f"trigger {name}: не найдена конструкция AFTER ... ON ... FOR EACH ROW")
        return
    event, table, action = match.groups()
    if table not in schema:
        errors.append(f"trigger {name}: таблица {table} отсутствует в схеме")
        return
    try:
        stmt = sqlglot.parse_one(action, read="mysql")
    except ParseError as exc:
        errors.append(f"trigger {name}: тело не разбирается — {exc}")
        return
    if isinstance(stmt, exp.Insert):
        target = stmt.this
        target_table = target.this.name if isinstance(target.this, exp.Table) else target.this.this.name
        if target_table not in schema:
            errors.append(f"trigger {name}: INSERT в неизвестную таблицу {target_table}")
        else:
            insert_cols = {c.name for c in target.expressions}
            unknown = insert_cols - schema[target_table]
            if unknown:
                errors.append(f"trigger {name}: в {target_table} нет колонок {sorted(unknown)}")
    trigger_ctx = {"new": schema[table], "old": schema[table]}
    check_columns(stmt, schema, views, f"trigger {name}", errors, trigger_ctx)


def main() -> int:
    schema = load_schema()
    views = load_views()
    errors: list[str] = []
    total = 0

    for filename in FILES:
        path = SQL / filename
        if not path.exists():
            print(f"[SKIP] {filename}: файл не найден")
            continue
        checked = 0
        for raw in split_statements(path.read_text(encoding="utf-8")):
            body = strip_comments(raw)
            if not body:
                continue
            upper = body.upper()
            if any(upper.startswith(p) for p in SKIP_PREFIXES):
                continue
            checked += 1
            total += 1

            if upper.startswith("CREATE TRIGGER"):
                name = re.search(r"CREATE\s+TRIGGER\s+(\w+)", body, re.I).group(1)
                check_trigger(body, schema, views, errors, name)
                continue

            try:
                parsed = sqlglot.parse_one(body, read="mysql")
            except ParseError as exc:
                errors.append(f"{filename}: не разбирается {body[:100]}... — {exc}")
                continue

            if isinstance(parsed, exp.Command):
                # GRANT / CREATE ROLE / CREATE USER — проверяем объекты вручную
                continue

            if isinstance(parsed, (exp.Select, exp.Insert, exp.Update)):
                check_columns(parsed, schema, views, filename, errors)

        print(f"[ OK ] {filename}: операторов — {checked}")

    # Проверка объектов в GRANT
    known = set(schema) | set(views)
    for filename in ("06_grants_mysql.sql", "07_grants_mariadb.sql"):
        text = (SQL / filename).read_text(encoding="utf-8")
        for obj in re.findall(r"ON\s+api_platform\.(\w+)\s+TO", text):
            if obj != "*" and obj not in known:
                errors.append(f"{filename}: GRANT на несуществующий объект {obj}")

    print(f"\nТаблиц в схеме: {len(schema)}; представлений: {len(views)}")
    print(f"Всего проверено операторов: {total}")
    if errors:
        print(f"\nОШИБКИ ({len(errors)}):")
        for err in errors:
            print("  -", err)
        return 1
    print("Ошибок не найдено.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
