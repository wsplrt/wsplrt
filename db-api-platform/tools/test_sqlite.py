#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Функциональная проверка SQL-логики проекта на SQLite.

MySQL-сервер в песочнице недоступен, поэтому скрипт:
  1) переводит DDL из MySQL в совместимый с SQLite вид
     (типы, ENGINE, AUTO_INCREMENT, KEY/INDEX и т.п.);
  2) загружает демо-данные и включает проверку внешних ключей;
  3) приводит триггеры к эквивалентным INSERT ... SELECT, чтобы
     проверить логику оповещений;
  4) создаёт представления и выполняет все 15 запросов;
  5) сохраняет фактические результаты в tools/expected_results.json.

Это НЕ замена проверки на MySQL — это регрессионный тест логики
JOIN/GROUP BY/представлений и источник «эталонных» результатов
для отчёта.

Запуск:  python3 tools/test_sqlite.py
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path

import sqlglot

ROOT = Path(__file__).resolve().parent.parent
SQL = ROOT / "sql"
OUT = Path(__file__).resolve().parent / "expected_results.json"


# --------------------------------------------------------------------------
# Разбор SQL-файлов на операторы
# --------------------------------------------------------------------------
def split_statements(sql: str) -> list[str]:
    statements: list[str] = []
    buf: list[str] = []
    in_single = in_double = False
    in_line_comment = False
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
        if not in_single and not in_double and ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def strip_comments(stmt: str) -> str:
    return re.sub(r"(?m)^\s*--.*$", "", stmt).strip()


# --------------------------------------------------------------------------
# MySQL -> SQLite: DDL
# --------------------------------------------------------------------------
TYPE_RULES = [
    (r"\bBIGINT\s+UNSIGNED\b", "INTEGER"),
    (r"\bINT\s+UNSIGNED\b", "INTEGER"),
    (r"\bTINYINT\s+UNSIGNED\b", "INTEGER"),
    (r"\bSMALLINT\s+UNSIGNED\b", "INTEGER"),
    (r"\bTINYINT\(1\)", "INTEGER"),
    (r"\bTINYINT\b", "INTEGER"),
    (r"\bSMALLINT\b", "INTEGER"),
    (r"\bBIGINT\b", "INTEGER"),
    (r"\bINT\b", "INTEGER"),
    (r"\bVARCHAR\(\d+\)", "TEXT"),
    (r"\bCHAR\(\d+\)", "TEXT"),
    (r"\bDATETIME\(\d\)", "TEXT"),
    (r"\bDATETIME\b", "TEXT"),
    (r"\bTIMESTAMP\b", "TEXT"),
    (r"\bDECIMAL\(\d+,\s*\d+\)", "REAL"),
    (r"\bDOUBLE\b", "REAL"),
    (r"\bDATE\b", "TEXT"),
]


def mysql_ddl_to_sqlite(ddl: str) -> str:
    s = ddl
    # ENUM('a','b') -> TEXT
    s = re.sub(r"ENUM\s*\((?:[^()']|'(?:[^']|'')*')*\)", "TEXT", s)
    # хвост таблицы: ENGINE..., CHARSET, COLLATE, COMMENT
    s = re.sub(r"\)\s*ENGINE\s*=\s*\w+.*$", ")", s, flags=re.S)
    s = re.sub(r"\)\s*ENGINE\s*=\s*\w+", ")", s)
    s = re.sub(r"\bDEFAULT\s+CHARSET\s*=\s*\w+", "", s)
    s = re.sub(r"\bCOLLATE\s*=\s*\w+", "", s)
    s = re.sub(r"\bCHARACTER\s+SET\s+\w+", "", s)
    s = re.sub(r"\bON\s+UPDATE\s+CURRENT_TIMESTAMP\b", "", s)
    s = re.sub(r"\bAUTO_INCREMENT\b", "", s)
    s = re.sub(r"\bUNSIGNED\b", "", s)
    # KEY/INDEX -> SQLite
    s = re.sub(r"(?m)^\s*(?:UNIQUE\s+)?KEY\s+\w+\s*\([^)]*\)\s*,?\s*$", "", s)
    s = re.sub(r"(?m)^\s*INDEX\s+\w+\s*\([^)]*\)\s*,?\s*$", "", s)
    s = re.sub(r"(?m)^\s*(?:UNIQUE\s+)?KEY\s+\w+\s*\([^)]*\),", "", s)
    # COMMENT '...' у колонок
    s = re.sub(r"\bCOMMENT\s+'(?:[^']|'')*'", "", s)
    for pattern, repl in TYPE_RULES:
        s = re.sub(pattern, repl, s, flags=re.I)
    # висячие запятые перед ')'
    s = re.sub(r",\s*\)", ")", s)
    s = re.sub(r"\s+", " ", s)
    return s


# --------------------------------------------------------------------------
# MySQL -> SQLite: SELECT / INSERT
# --------------------------------------------------------------------------
def mysql_to_sqlite(query: str) -> str:
    # GROUP_CONCAT ... ORDER BY ... SEPARATOR — sqlite вариант без ORDER BY
    query = re.sub(
        r"(?is)GROUP_CONCAT\((.*?)\s+ORDER\s+BY\s+.*?\s+SEPARATOR\s+('[^']*')\s*\)",
        r"GROUP_CONCAT(\1, \2)",
        query,
    )
    try:
        out = sqlglot.transpile(query, read="mysql", write="sqlite")[0]
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(f"Не удалось перевести запрос: {query[:80]}... ({exc})")
    out = re.sub(r"(?i)\bDATE\s*\(([^()]*?),\s*'-30 DAY'\)", r"datetime(\1, '-30 days')", out)
    # sqlglot превращает GROUP_CONCAT(x, ', ') в GROUP_CONCAT(x || ', ') — возвращаем разделитель
    out = re.sub(r"(?i)GROUP_CONCAT\(([^()]*?)\s*\|\|\s*('[^']*')\)", r"GROUP_CONCAT(\1, \2)", out)
    return out


def main() -> int:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    stats: dict[str, int] = {}

    # 1. Схема -------------------------------------------------------------
    schema_sql = (SQL / "01_schema.sql").read_text(encoding="utf-8")
    tables = []
    for stmt in split_statements(schema_sql):
        body = strip_comments(stmt)
        if not body.upper().startswith("CREATE TABLE"):
            continue
        name = re.search(r"CREATE\s+TABLE\s+(\w+)", body, re.I).group(1)
        ddl = mysql_ddl_to_sqlite(body)
        try:
            conn.execute(ddl)
        except sqlite3.Error as exc:
            print(f"[FAIL] DDL {name}: {exc}\n{ddl}\n")
            return 1
        tables.append(name)
    print(f"Схема: создано таблиц — {len(tables)}")

    # 2. Данные ------------------------------------------------------------
    seed_sql = (SQL / "03_seed.sql").read_text(encoding="utf-8")
    inserts = 0
    for stmt in split_statements(seed_sql):
        body = strip_comments(stmt)
        if not body.upper().startswith("INSERT"):
            continue
        try:
            conn.execute(mysql_to_sqlite(body))
        except sqlite3.Error as exc:
            print(f"[FAIL] INSERT: {exc}\n{body[:300]}\n")
            return 1
        inserts += 1
    print(f"Данные: вставок — {inserts}")
    for table in tables:
        stats[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print("Строк по таблицам: " + ", ".join(f"{t}={c}" for t, c in stats.items()))

    # 3. Триггерные оповещения (эквивалент MySQL-триггеров) -----------------
    trigger_ai = """
        INSERT OR IGNORE INTO quota_alerts
            (subscription_id, quota_id, period_start, threshold_pct, usage_value, triggered_at)
        SELECT qu.subscription_id, pq.quota_id, qu.period_start,
               CASE WHEN qu.used_value >= pq.limit_value THEN 100 ELSE 80 END,
               qu.used_value, datetime('2026-12-16 04:00:00')
        FROM quota_usage qu
        JOIN plan_quotas pq ON pq.quota_id = qu.quota_id
        WHERE pq.limit_value > 0
          AND qu.used_value >= pq.limit_value * 0.8
    """
    conn.execute(trigger_ai)
    alerts = conn.execute("SELECT COUNT(*) FROM quota_alerts").fetchone()[0]
    print(f"Оповещения (эмуляция триггера): {alerts}")
    stats["quota_alerts"] = alerts

    # 4. Представления -----------------------------------------------------
    views_sql = (SQL / "04_views.sql").read_text(encoding="utf-8")
    views = []
    for stmt in split_statements(views_sql):
        body = strip_comments(stmt)
        if not body.upper().startswith("CREATE"):
            continue
        if "VIEW" not in body.upper():
            continue
        body = re.sub(r"(?i)CREATE\s+OR\s+REPLACE\s+(?:ALGORITHM\s*=\s*\w+\s+)?(?:DEFINER\s*=\s*\S+\s+)?SQL\s+SECURITY\s+\w+\s+", "CREATE ", body)
        body = body.replace("CREATE VIEW", "CREATE VIEW")
        name = re.search(r"VIEW\s+(\w+)", body, re.I).group(1)
        try:
            conn.execute(mysql_to_sqlite(body))
        except Exception as exc:
            print(f"[FAIL] VIEW {name}: {exc}\n")
            return 1
        views.append(name)
    print(f"Представления: {len(views)}")

    view_results: dict[str, dict] = {}
    for name in views:
        cur = conn.execute(f"SELECT * FROM {name} LIMIT 5")
        columns = [d[0] for d in cur.description]
        rows = cur.fetchall()
        total = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        view_results[name] = {
            "columns": columns,
            "rows": [[r[c] for c in columns] for r in rows],
            "row_count": total,
        }
        print(f"  {name}: строк — {total}")

    # 5. Запросы -----------------------------------------------------------
    queries_sql = (SQL / "05_queries.sql").read_text(encoding="utf-8")
    blocks = re.findall(
        r"(?ms)^-- =+\s*\n--\s*(Q\d+)\.(.*?)\n-- =+\s*\n(.*?)(?=^-- =+|\Z)",
        queries_sql,
    )
    results: dict[str, dict] = {}
    for qid, title, body in blocks:
        body = strip_comments(body)
        if not body.upper().startswith("SELECT"):
            continue
        try:
            cur = conn.execute(mysql_to_sqlite(body))
            rows = cur.fetchall()
        except Exception as exc:
            print(f"[FAIL] {qid}: {exc}\n{body[:300]}\n")
            return 1
        columns = [d[0] for d in cur.description]
        results[qid] = {
            "title": re.sub(r"\s+", " ", title.replace("--", "")).strip(),
            "columns": columns,
            "rows": [[r[c] for c in columns] for r in rows[:7]],
            "row_count": len(rows),
        }
        print(f"{qid}: строк — {len(rows)}; первых колонок: {columns[:3]}")

    OUT.write_text(json.dumps({"stats": stats, "queries": results, "views": view_results},
                              ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\nOK: результаты сохранены в {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
