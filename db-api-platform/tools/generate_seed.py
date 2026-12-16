#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Генератор демонстрационных данных для БД api_platform.

Запуск:  python3 tools/generate_seed.py
Результат: sql/03_seed.sql

Данные детерминированы (фиксированный seed), поэтому файл можно
перегенерировать и получить тот же результат.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from pathlib import Path

random.seed(2026)
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "sql" / "03_seed.sql"

lines: list[str] = []


def q(value) -> str:
    """SQL-литерал."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (datetime, date)):
        return "'" + value.strftime("%Y-%m-%d %H:%M:%S" if isinstance(value, datetime) else "%Y-%m-%d") + "'"
    return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"


def insert(table: str, columns: list[str], rows: list[tuple], comment: str | None = None) -> None:
    if comment:
        lines.append("")
        lines.append(f"-- {comment}")
    if not rows:
        return
    lines.append(f"INSERT INTO {table} ({', '.join(columns)}) VALUES")
    chunks = []
    for row in rows:
        chunks.append("  (" + ", ".join(q(v) for v in row) + ")")
    lines.append(",\n".join(chunks) + ";")
    lines.append(f"-- строк: {len(rows)}")


# ---------------------------------------------------------------- справочники
roles = [
    (1, "platform_admin",   "Администратор платформы", "Полный доступ, управление пользователями и правами", 1),
    (2, "vendor_manager",   "Менеджер вендоров",       "Онбординг, аккредитация и жизненный цикл вендоров", 1),
    (3, "support_engineer", "Инженер поддержки",       "Диагностика подписок, ключей и лимитов", 1),
    (4, "billing_analyst",  "Аналитик биллинга",       "Тарифы, квоты и сверхлимитное потребление", 1),
    (5, "data_analyst",     "Аналитик данных",         "Только чтение отчётности и представлений", 1),
    (6, "auditor",          "Аудитор",                 "Только чтение журналов и истории статусов", 1),
]

vendor_statuses = [
    (1, "draft",        "Черновик",             "Вендор зарегистрирован, документы не поданы", 0, 10),
    (2, "review",       "На проверке",          "Аккредитация и проверка API-контрактов", 0, 20),
    (3, "active",       "Активен",              "API опубликованы, подписки разрешены", 0, 30),
    (4, "suspended",    "Приостановлен",        "Доступ ограничен до устранения нарушений", 0, 40),
    (5, "deprecated",   "Выводится из эксплуатации", "Продукты закрыты для новых подписок", 0, 50),
    (6, "archived",     "Архив",                "Сотрудничество завершено, данные только для чтения", 1, 60),
]

metrics = [
    (1, "requests",     "Количество запросов", "шт."),
    (2, "bandwidth_mb", "Трафик ответов",      "МБ"),
    (3, "tokens",       "Обработанные токены", "шт."),
    (4, "storage_gb",   "Хранилище данных",    "ГБ"),
]

# ------------------------------------------------------------------- люди
users = [
    (1,  "a.kovaleva@apiplatform.io",   "Анна Ковалёва",     1, 1, "2024-01-05 09:00:00"),
    (2,  "e.morozov@apiplatform.io",    "Егор Морозов",      2, 1, "2024-01-08 09:00:00"),
    (3,  "i.smirnova@apiplatform.io",   "Ирина Смирнова",    2, 1, "2024-02-12 09:00:00"),
    (4,  "d.orlov@apiplatform.io",      "Дмитрий Орлов",     2, 1, "2024-03-01 09:00:00"),
    (5,  "k.nikolaeva@apiplatform.io",  "Ксения Николаева",  3, 1, "2024-03-11 09:00:00"),
    (6,  "p.volkov@apiplatform.io",     "Павел Волков",      3, 0, "2024-04-02 09:00:00"),
    (7,  "s.lebedev@apiplatform.io",    "Сергей Лебедев",    4, 1, "2024-04-15 09:00:00"),
    (8,  "m.zaitseva@apiplatform.io",   "Мария Зайцева",     5, 1, "2024-05-06 09:00:00"),
    (9,  "a.frolov@apiplatform.io",     "Артём Фролов",      6, 1, "2024-05-20 09:00:00"),
    (10, "t.guseva@apiplatform.io",     "Татьяна Гусева",    2, 1, "2024-06-03 09:00:00"),
]
USER_PW = "$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy"  # демонстрационный хеш

# ----------------------------------------------------------------- вендоры
vendors = [
    (1, "NWX",      "NordWeather Analytics",  "NordWeather Analytics Oy",     "FI", "https://nordweather.example",  "partners@nordweather.example", 3, "2024-02-05"),
    (2, "HMD",      "Helsinki Mobility Data", "Helsinki Mobility Data Oy",     "FI", "https://hmobility.example",     "api@hmobility.example",        3, "2024-03-18"),
    (3, "ARCPAY",   "Arctic Payments",        "Arctic Payments AS",            "EE", "https://arcticpay.example",     "integrations@arcticpay.example", 3, "2024-05-22"),
    (4, "SIBLOG",   "Siberia Logistics API",  "Siblog Transport LLC",          "RU", "https://siblog.example",        "dev@sidblog.example",          4, "2024-07-01"),
    (5, "MEDSCAN",  "MedScan Imaging",        "MedScan Imaging GmbH",          "DE", "https://medscan.example",       "dicom@medscan.example",        3, "2024-09-09"),
    (6, "GRID",     "GreenGrid Energy",       "GreenGrid Energy AB",           "SE", "https://greengrid.example",     "pilot@greengrid.example",      2, "2026-11-01"),
    (7, "TALKTEL",  "TalkTel Messaging",      "TalkTel Sp. z o.o.",            "PL", "https://talktel.example",       "sms@talktel.example",          3, "2024-11-14"),
    (8, "OLDFEED",  "OldFeed Market Data",    "OldFeed Data B.V.",             "NL", "https://oldfeed.example",       "sales@oldfeed.example",        5, "2021-04-01"),
    (9, "LEGMAP",   "Legacy Maps Service",    "Legacy Maps Ltd",               "GB", "https://legacymaps.example",    "ops@legacymaps.example",       6, "2019-06-20"),
]

vendor_managers = [
    (1, 2, "2024-02-05", 1), (1, 10, "2024-02-05", 0),
    (2, 4, "2024-03-18", 1),
    (3, 2, "2024-05-22", 1), (3, 3, "2024-06-01", 0),
    (4, 3, "2024-07-01", 1),
    (5, 4, "2024-09-09", 1),
    (6, 10, "2026-11-01", 1),
    (7, 2, "2024-11-14", 1),
    (8, 3, "2021-04-01", 1),
    (9, 4, "2019-06-20", 1),
    (3, 10, "2025-02-10", 0),
    (1, 4, "2025-09-01", 0),
]

history = [
    (1, None, 1, 2,     "2024-01-15 10:15:00", "Регистрация вендора"),
    (1, 1,    2, 10,    "2024-01-22 11:40:00", "Документы поданы на аккредитацию"),
    (1, 2,    3, 2,     "2024-02-05 14:05:00", "Аккредитация пройдена"),
    (2, None, 1, 4,     "2024-02-20 09:30:00", "Регистрация вендора"),
    (2, 1,    2, 10,    "2024-03-01 10:00:00", "Документы поданы на аккредитацию"),
    (2, 2,    3, 4,     "2024-03-18 16:20:00", "Аккредитация пройдена"),
    (3, None, 1, 3,     "2024-04-10 12:00:00", "Регистрация вендора"),
    (3, 1,    2, 3,     "2024-05-02 09:15:00", "Документы поданы на аккредитацию"),
    (3, 2,    3, 2,     "2024-05-22 15:45:00", "Аккредитация пройдена"),
    (4, None, 1, 3,     "2024-06-05 11:10:00", "Регистрация вендора"),
    (4, 1,    2, 3,     "2024-06-20 10:25:00", "Документы поданы на аккредитацию"),
    (4, 2,    3, 3,     "2024-07-01 13:00:00", "Аккредитация пройдена"),
    (4, 3,    4, 3,     "2026-09-12 17:30:00", "Нарушение SLA: доступность ниже 97 %"),
    (5, None, 1, 4,     "2024-08-01 09:00:00", "Регистрация вендора"),
    (5, 1,    2, 4,     "2024-08-25 12:15:00", "Документы поданы на аккредитацию"),
    (5, 2,    3, 4,     "2024-09-09 10:50:00", "Аккредитация пройдена"),
    (6, None, 1, 10,    "2026-11-01 09:00:00", "Пилотный онбординг"),
    (6, 1,    2, 10,    "2026-11-20 14:00:00", "Заявка на аккредитацию"),
    (7, None, 1, 3,     "2024-10-20 10:00:00", "Регистрация вендора"),
    (7, 1,    2, 3,     "2024-11-01 09:40:00", "Документы поданы на аккредитацию"),
    (7, 2,    3, 2,     "2024-11-14 11:20:00", "Аккредитация пройдена"),
    (8, None, 1, 3,     "2021-03-01 09:00:00", "Регистрация вендора"),
    (8, 1,    2, 3,     "2021-03-15 10:30:00", "Документы поданы на аккредитацию"),
    (8, 2,    3, 3,     "2021-04-01 12:00:00", "Аккредитация пройдена"),
    (8, 3,    5, 3,     "2026-06-15 16:00:00", "Продукт выводится из эксплуатации"),
    (9, None, 1, 4,     "2019-05-20 09:00:00", "Регистрация вендора"),
    (9, 1,    2, 4,     "2019-06-01 10:10:00", "Документы поданы на аккредитацию"),
    (9, 2,    3, 4,     "2019-06-20 11:30:00", "Аккредитация пройдена"),
    (9, 3,    5, 4,     "2026-01-10 15:00:00", "Прекращение поддержки продукта"),
    (9, 5,    6, 4,     "2026-03-01 09:15:00", "Контракт закрыт, вендор в архиве"),
]

reviews = [
    (1, 2, "approved", "Аккредитация пройдена, SLA подтверждён", "2024-02-05 13:50:00"),
    (2, 4, "approved", "Документы и контракты в порядке", "2024-03-18 16:10:00"),
    (3, 2, "approved", "PCI DSS подтверждён", "2024-05-22 15:30:00"),
    (4, 3, "changes_requested", "Требуется обновить SLA и контакты", "2024-06-25 10:00:00"),
    (4, 3, "approved", "Замечания устранены", "2024-07-01 12:50:00"),
    (5, 4, "approved", "Медицинские данные: подтверждена обработка", "2024-09-09 10:40:00"),
    (6, 10, "changes_requested", "Не хватает описания тарифов и квот", "2026-11-22 11:00:00"),
    (7, 2, "approved", "Аккредитация пройдена", "2024-11-14 11:10:00"),
    (8, 3, "approved", "Аккредитация пройдена", "2021-04-01 11:50:00"),
    (8, 3, "approved", "Перевод в deprecated согласован", "2026-06-15 15:50:00"),
    (9, 4, "approved", "Аккредитация пройдена", "2019-06-20 11:20:00"),
    (9, 4, "approved", "Архивирование согласовано", "2026-03-01 09:00:00"),
]

# ------------------------------------------------------------------ продукты
# (id, vendor_id, code, name, version, category, description, is_public, published_at, retired_at)
products = [
    (1,  1, "NWX-FORECAST", "Weather Forecast API",   "v2", "weather",     "Прогноз погоды по координатам на 10 суток", 1, "2024-02-10 12:00:00", None),
    (2,  1, "NWX-ALERTS",   "Weather Alerts API",     "v1", "weather",     "Штормовые предупреждения и уведомления", 1, "2024-04-02 12:00:00", None),
    (3,  1, "NWX-CLIMATE",  "Historical Climate API", "v1", "climate",     "Климатические нормы и тренды с 1990 года", 1, "2024-06-15 12:00:00", None),
    (4,  2, "HMD-TRANSIT",  "Transit Realtime API",   "v1", "mobility",    "Позиции транспорта и остановки в реальном времени", 1, "2024-03-25 12:00:00", None),
    (5,  2, "HMD-JOURNEY",  "Journey Planner API",    "v2", "mobility",    "Построение маршрутов с пересадками", 1, "2024-05-06 12:00:00", None),
    (6,  3, "ARCPAY-PAYINIT", "Payments Initiation API", "v3", "payments", "Инициирование платежей PSD2", 1, "2024-05-30 12:00:00", None),
    (7,  3, "ARCPAY-ACCTINFO", "Account Information API", "v2", "payments", "Данные счетов с согласия клиента", 1, "2024-06-10 12:00:00", None),
    (8,  3, "ARCPAY-FXRATES", "FX Rates API",         "v1", "finance",     "Курсы валют и история изменений", 1, "2024-07-01 12:00:00", None),
    (9,  4, "SIBLOG-SHIP",  "Shipment Tracking API",  "v1", "logistics",   "Трекинг отправлений по всей Сибири", 1, "2024-07-15 12:00:00", None),
    (10, 4, "SIBLOG-SLOTS", "Warehouse Slots API",    "v1", "logistics",   "Бронирование слотов на складах", 1, "2024-08-01 12:00:00", None),
    (11, 5, "MEDSCAN-DICOM", "DICOM Gateway API",     "v1", "healthcare",  "Передача исследований DICOM", 1, "2024-09-20 12:00:00", None),
    (12, 6, "GRID-USAGE",   "Grid Consumption API",   "v1", "energy",      "Потребление и прогноз по умным счётчикам", 0, None, None),
    (13, 7, "TALKTEL-SMS",  "SMS Gateway API",        "v1", "messaging",   "Отправка SMS и статусы доставки", 1, "2024-11-20 12:00:00", None),
    (14, 8, "OLDFEED-QUOTES", "Market Quotes API",    "v1", "market-data", "Котировки акций в реальном времени", 0, "2021-04-10 12:00:00", None),
]

endpoints_raw = {
    1: [("GET", "/v2/forecast", "Прогноз на 10 суток"),
        ("GET", "/v2/forecast/hourly", "Почасовой прогноз"),
        ("GET", "/v2/locations/{locationId}", "Прогноз по локации"),
        ("GET", "/v2/locations", "Поиск локации")],
    2: [("GET", "/v1/alerts", "Активные предупреждения"),
        ("GET", "/v1/alerts/{alertId}", "Детали предупреждения"),
        ("POST", "/v1/alerts/subscriptions", "Подписка на уведомления")],
    3: [("GET", "/v1/climate/normals", "Климатические нормы"),
        ("GET", "/v1/climate/trends", "Тренды по станциям")],
    4: [("GET", "/v1/vehicles", "Все транспортные средства"),
        ("GET", "/v1/vehicles/{vehicleId}", "Позиция транспортного средства"),
        ("GET", "/v1/routes/{routeId}/stops", "Остановки маршрута")],
    5: [("POST", "/v2/journey/plan", "Построить маршрут"),
        ("GET", "/v2/journey/{journeyId}", "Детали маршрута"),
        ("GET", "/v2/disruptions", "Сбои в движении")],
    6: [("POST", "/v3/payments", "Создать платёж"),
        ("GET", "/v3/payments/{paymentId}", "Статус платежа"),
        ("POST", "/v3/payments/{paymentId}/refund", "Возврат платежа"),
        ("GET", "/v3/payments", "Список платежей")],
    7: [("GET", "/v2/accounts", "Список счетов"),
        ("GET", "/v2/accounts/{accountId}", "Баланс и реквизиты"),
        ("GET", "/v2/accounts/{accountId}/transactions", "Операции по счёту")],
    8: [("GET", "/v1/rates", "Текущие курсы"),
        ("GET", "/v1/rates/{base}/{quote}", "Курс пары валют"),
        ("GET", "/v1/rates/history", "История курсов")],
    9: [("GET", "/v1/shipments/{trackingNumber}", "Трекинг отправления"),
        ("POST", "/v1/shipments", "Создать отправление"),
        ("GET", "/v1/shipments", "Список отправлений")],
    10: [("GET", "/v1/warehouses/{warehouseId}/slots", "Свободные слоты"),
         ("POST", "/v1/bookings", "Забронировать слот"),
         ("DELETE", "/v1/bookings/{bookingId}", "Отменить бронь")],
    11: [("GET", "/v1/studies/{studyId}", "Метаданные исследования"),
         ("GET", "/v1/studies/{studyId}/instances", "Список снимков"),
         ("POST", "/v1/studies", "Загрузить исследование")],
    12: [("GET", "/v1/metering/consumption", "Потребление по счётчику"),
         ("GET", "/v1/metering/price", "Тариф на энергию"),
         ("GET", "/v1/metering/forecast", "Прогноз потребления")],
    13: [("POST", "/v1/messages", "Отправить SMS"),
         ("GET", "/v1/messages/{messageId}", "Статус доставки"),
         ("POST", "/v1/senders", "Регистрация отправителя")],
    14: [("GET", "/v1/quotes/{symbol}", "Котировка инструмента"),
         ("GET", "/v1/quotes", "Пакет котировок"),
         ("GET", "/v1/quotes/history", "История котировок")],
}

endpoints: list[tuple] = []
ep_id = 0
ep_by_product: dict[int, list[int]] = {}
for pid, items in endpoints_raw.items():
    ep_by_product[pid] = []
    for method, path, summary in items:
        ep_id += 1
        endpoints.append((ep_id, pid, method, path, summary, 0))
        ep_by_product[pid].append(ep_id)

# -------------------------------------------------------------------- тарифы
plan_prices = {1: 149, 2: 99, 3: 129, 4: 179, 5: 219, 6: 299, 7: 249,
               8: 99, 9: 189, 10: 129, 11: 349, 12: 199, 13: 59, 14: 89}

plans: list[tuple] = []
plan_by_product: dict[int, dict[str, int]] = {}
plan_id = 0
for p in products:
    pid = p[0]
    price = plan_prices[pid]
    for tier, code, name, pr, rps, active in (
        ("free", f"{p[2].lower()}-free", "Free", 0, 5, 1),
        ("business", f"{p[2].lower()}-business", "Business", price, 50, 0 if pid == 14 else 1),
    ):
        plan_id += 1
        plans.append((plan_id, pid, code, name, pr, "EUR", rps, active))
        plan_by_product.setdefault(pid, {})[tier] = plan_id

plan_quotas: list[tuple] = []
quota_by_plan: dict[int, list[int]] = {}
quota_id = 0
bandwidth_factor = {1: 1, 2: 1, 3: 1, 4: 1, 5: 1, 6: 2, 7: 2, 8: 1, 9: 1, 10: 1, 11: 4, 12: 1, 13: 1, 14: 1}
for pl in plans:
    pid = pl[1]
    tier = "free" if pl[3] == "Free" else "business"
    req_limit = 10000 if tier == "free" else 500000
    bw_limit = 5000 * bandwidth_factor[pid] if tier == "free" else 250000 * bandwidth_factor[pid]
    quota_by_plan[pl[0]] = []
    for metric_id, limit, overage in (
        (1, req_limit, None if tier == "free" else 0.000010),
        (2, bw_limit, None if tier == "free" else 0.000200),
    ):
        quota_id += 1
        plan_quotas.append((quota_id, pl[0], metric_id, "month", limit, overage))
        quota_by_plan[pl[0]].append(quota_id)

# ------------------------------------------------------------ потребители
apps = [
    (1, "Aurora Dashboard", "ops@nordic-insights.example", "Nordic Insights Oy", "active", "2025-01-15 10:00:00"),
    (2, "RouteWise", "dev@routewise.example", "RouteWise Ltd", "active", "2025-10-20 11:30:00"),
    (3, "PayLink Checkout", "team@paylink.example", "PayLink AB", "active", "2025-08-05 09:15:00"),
    (4, "ColdChain Monitor", "support@frigo.example", "Frigo Systems", "active", "2025-07-11 14:00:00"),
    (5, "Radiology Portal", "it@medview.example", "MedView GmbH", "active", "2025-04-25 10:45:00"),
    (6, "HomeEnergy App", "hello@greenhome.example", "GreenHome Ltd", "active", "2026-10-30 12:00:00"),
    (7, "SmsNotify", "billing@notifyme.example", "NotifyMe Sp. z o.o.", "suspended", "2025-03-14 16:20:00"),
    (8, "QuantDesk", "api@quantdesk.example", "QuantDesk BV", "active", "2024-01-20 08:50:00"),
    (9, "TravelMate", "dev@travelmate.example", "TravelMate Oy", "active", "2026-01-25 13:10:00"),
    (10, "FleetOps", "ops@fleetops.example", "FleetOps AS", "active", "2026-02-18 09:40:00"),
    (11, "CityPulse", "data@citypulse.example", "Helsinki City", "active", "2026-11-20 15:30:00"),
    (12, "DataHarvest", "kontakt@dataharvest.example", "DataHarvest GmbH", "closed", "2023-08-15 10:00:00"),
]

subs_raw = [
    (1, 1, 1, "free", "active", "2025-03-01", None),
    (2, 1, 1, "business", "active", "2025-06-15", None),
    (3, 2, 5, "business", "active", "2026-01-10", None),
    (4, 2, 4, "free", "active", "2025-11-05", None),
    (5, 3, 6, "business", "active", "2025-09-01", None),
    (6, 3, 7, "business", "active", "2025-09-01", None),
    (7, 3, 8, "free", "active", "2026-04-01", None),
    (8, 4, 9, "business", "suspended", "2025-08-10", None),
    (9, 4, 10, "free", "cancelled", "2025-08-10", "2026-05-31"),
    (10, 5, 11, "business", "active", "2025-05-12", None),
    (11, 6, 12, "free", "trial", "2026-11-25", "2026-12-25"),
    (12, 7, 13, "free", "suspended", "2025-04-01", None),
    (13, 8, 14, "free", "expired", "2024-02-01", "2026-06-30"),
    (14, 9, 2, "free", "active", "2026-02-01", None),
    (15, 9, 4, "free", "active", "2026-02-01", None),
    (16, 10, 10, "free", "trial", "2026-12-05", "2027-01-05"),
    (17, 11, 5, "free", "active", "2026-03-01", None),
    (18, 11, 1, "free", "active", "2026-03-01", None),
    (19, 3, 3, "business", "active", "2026-05-20", None),
    (20, 12, 14, "business", "expired", "2023-09-01", "2025-12-31"),
    (21, 2, 3, "free", "active", "2026-06-01", None),
    (22, 1, 4, "free", "trial", "2026-12-10", "2027-01-10"),
    (23, 8, 8, "business", "active", "2026-07-01", None),
    (24, 10, 4, "business", "active", "2026-07-15", None),
    (25, 6, 11, "business", "active", "2026-08-01", None),
    (26, 9, 3, "free", "active", "2026-09-01", None),
]

subscriptions: list[tuple] = []
sub_meta: dict[int, dict] = {}
for sid, app_id, product_id, tier, status, starts, ends in subs_raw:
    plan_id_ = plan_by_product[product_id][tier]
    created = datetime.strptime(starts, "%Y-%m-%d").replace(hour=9, minute=0)
    subscriptions.append((sid, app_id, plan_id_, status, starts, ends, created))
    sub_meta[sid] = dict(app_id=app_id, product_id=product_id, plan_id=plan_id_, status=status,
                         starts=starts, ends=ends)

# --------------------------------------------------------------------- ключи
keys: list[tuple] = []
key_meta: dict[int, dict] = {}
key_id = 0
for sid, meta in sub_meta.items():
    if meta["status"] in ("active", "trial", "suspended"):
        n = 2 if sid in (2, 5, 10, 19, 23) else 1
        for i in range(n):
            key_id += 1
            prefix = "ak_live_" + f"{key_id:04d}"[:4] if meta["status"] != "trial" else "ak_test_" + f"{key_id:04d}"[:4]
            digest = f"{key_id:064x}"[::-1]
            created = datetime.strptime(meta["starts"], "%Y-%m-%d").replace(hour=10, minute=30)
            revoked = None
            active = 1
            if i == 1:
                active = 0
                revoked = created + timedelta(days=120)
            last_used = datetime(2026, 12, 15, 22, 5) - timedelta(minutes=key_id * 7) if active else None
            expires = datetime(2027, 12, 31, 23, 59) if active else None
            keys.append((key_id, sid, prefix, digest, "Ключ " + ("основной" if i == 0 else "резервный"),
                         active, expires, last_used, created, revoked))
            key_meta[key_id] = dict(subscription_id=sid, active=bool(active), **meta)

# --------------------------------------------------------------------- квоты
usage_rows: list[tuple] = []
factors = [0.34, 0.58, 0.83, 1.07, 0.96, 1.24, 0.71, 0.45, 0.88, 1.02]
periods = [date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1)]
usage_id = 0
for sid, meta in sub_meta.items():
    if meta["status"] not in ("active", "trial", "suspended"):
        continue
    for period in periods:
        if meta["status"] == "trial" and period < date(2026, 12, 1):
            continue
        for quota_id_ in quota_by_plan[meta["plan_id"]]:
            limit = next(q[4] for q in plan_quotas if q[0] == quota_id_)
            usage_id += 1
            idx = (sid + quota_id_ + period.month) % len(factors)
            f = factors[idx]
            if sid in (12, 8):          # проблемные подписки — перерасход
                f = min(f, 0.9) if quota_id_ % 2 else 1.1
            used = int(limit * f)
            updated = datetime(period.year, period.month, 16, 3, 30)
            if period == date(2026, 12, 1):
                updated = datetime(2026, 12, 15, 3, 30)
            usage_rows.append((usage_id, sid, quota_id_, period, used, updated))

# --------------------------------------------------------------------- логи
logs: list[tuple] = []
active_keys = [k for k in keys if k[5] == 1]
log_id = 0
start = datetime(2026, 12, 1, 0, 0, 0)
for _ in range(900):
    key = active_keys[random.randrange(len(active_keys))]
    key_id_ = key[0]
    meta = key_meta[key_id_]
    product_eps = ep_by_product[meta["product_id"]]
    ep = product_eps[random.randrange(len(product_eps))]
    requested = start + timedelta(minutes=random.randrange(0, 15 * 24 * 60))
    r = random.random()
    status = 200 if r < 0.86 else (201 if r < 0.90 else (400 if r < 0.94 else (401 if r < 0.96 else (404 if r < 0.985 else 500))))
    latency = random.randint(18, 240) if status < 400 else random.randint(5, 90)
    if status == 500:
        latency = random.randint(400, 2500)
    req_b = random.randint(180, 2400)
    resp_b = random.randint(400, 26000) if status < 400 else random.randint(120, 900)
    ip = f"10.{random.randint(1, 60)}.{random.randint(0, 255)}.{random.randint(1, 254)}"
    log_id += 1
    logs.append((log_id, key_id_, ep, requested, status, latency, req_b, resp_b, ip))
logs.sort(key=lambda r: r[3])

# ------------------------------------------------------------- сборка файла
lines.append("-- =====================================================================")
lines.append("--  Файл: 03_seed.sql")
lines.append("--  Демонстрационные данные (сгенерированы tools/generate_seed.py)")
lines.append("--  Порядок загрузки: 01_schema.sql -> 02_triggers.sql -> 03_seed.sql")
lines.append("--  Оповещения quota_alerts создаются триггерами автоматически.")
lines.append("-- =====================================================================")
lines.append("")
lines.append("USE api_platform;")
lines.append("SET NAMES utf8mb4;")

insert("roles", ["role_id", "code", "name", "description", "is_internal"], roles, "Роли (справочник)")
insert("vendor_statuses", ["status_id", "code", "name", "description", "is_terminal", "sort_order"], vendor_statuses, "Статусы жизненного цикла вендора")
insert("metrics", ["metric_id", "code", "name", "unit"], metrics, "Метрики квот")
# users требуют 6 колонок — собираем явно
lines.append("")
lines.append("-- Пользователи платформы (пароль — только хеш)")
lines.append("INSERT INTO users (user_id, email, full_name, password_hash, role_id, is_active, created_at) VALUES")
chunks = []
for uid, email, name, role_id, is_active, created in users:
    chunks.append("  (" + ", ".join(q(v) for v in (uid, email, name, USER_PW, role_id, is_active, created)) + ")")
lines.append(",\n".join(chunks) + ";")
lines.append(f"-- строк: {len(users)}")

insert("vendors", ["vendor_id", "code", "name", "legal_name", "country_code", "website",
                   "contact_email", "current_status_id", "onboarded_at"], vendors,
       "Вендоры")

insert("vendor_managers", ["vendor_id", "user_id", "appointed_at", "is_primary"],
       vendor_managers, "M:N — менеджеры вендоров")

lines.append("")
lines.append("-- История жизненного цикла вендоров")
lines.append("INSERT INTO vendor_status_history (history_id, vendor_id, from_status_id, to_status_id, changed_by, changed_at, reason) VALUES")
chunks = []
for i, (vid, frm, to, by, at, reason) in enumerate(history, start=1):
    chunks.append("  (" + ", ".join(q(v) for v in (i, vid, frm, to, by, at, reason)) + ")")
lines.append(",\n".join(chunks) + ";")
lines.append(f"-- строк: {len(history)}")

lines.append("")
lines.append("-- Аккредитации вендоров")
lines.append("INSERT INTO vendor_reviews (review_id, vendor_id, reviewer_id, decision, comments, reviewed_at) VALUES")
chunks = []
for i, (vid, rev, dec, com, at) in enumerate(reviews, start=1):
    chunks.append("  (" + ", ".join(q(v) for v in (i, vid, rev, dec, com, at)) + ")")
lines.append(",\n".join(chunks) + ";")
lines.append(f"-- строк: {len(reviews)}")

insert("api_products", ["product_id", "vendor_id", "code", "name", "version", "category",
                        "description", "is_public", "published_at", "retired_at"], products,
       "API-продукты")

insert("api_endpoints", ["endpoint_id", "product_id", "http_method", "path", "summary", "is_deprecated"],
       endpoints, "Эндпоинты")

insert("plans", ["plan_id", "product_id", "code", "name", "monthly_price", "currency",
                 "rate_limit_per_sec", "is_active"], plans, "Тарифные планы")

insert("plan_quotas", ["quota_id", "plan_id", "metric_id", "quota_period", "limit_value", "overage_price"],
       plan_quotas, "Квоты тарифных планов")

insert("consumer_apps", ["app_id", "name", "owner_email", "company", "status", "created_at"],
       apps, "Приложения-потребители")

insert("subscriptions", ["subscription_id", "app_id", "plan_id", "status", "starts_on", "ends_on", "created_at"],
       subscriptions, "Подписки (M:N: приложения <-> планы)")

insert("api_keys", ["key_id", "subscription_id", "key_prefix", "key_hash", "label", "is_active",
                    "expires_at", "last_used_at", "created_at", "revoked_at"], keys, "API-ключи")

insert("quota_usage", ["usage_id", "subscription_id", "quota_id", "period_start", "used_value", "updated_at"],
       usage_rows, "Расход квот (триггеры создадут quota_alerts)")

insert("request_logs", ["log_id", "api_key_id", "endpoint_id", "requested_at", "status_code",
                        "latency_ms", "request_bytes", "response_bytes", "client_ip"], logs,
       "Журнал вызовов API (900 строк, 1–15 декабря 2026)")

lines.append("")
lines.append("-- Проверка: количество оповещений, созданных триггерами")
lines.append("-- SELECT COUNT(*) FROM quota_alerts;")
lines.append("")

OUT.write_text("\n".join(lines), encoding="utf-8")
print(f"OK: {OUT} ({OUT.stat().st_size} bytes)")
print(f"vendors={len(vendors)} products={len(products)} endpoints={len(endpoints)} plans={len(plans)} "
      f"quotas={len(plan_quotas)} subs={len(subscriptions)} keys={len(keys)} usage={len(usage_rows)} logs={len(logs)}")
