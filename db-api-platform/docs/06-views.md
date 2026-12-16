# 6. Представления (Views)

Представления создаются файлом `sql/04_views.sql` и объявлены с
`SQL SECURITY DEFINER`: они выполняются с правами владельца, поэтому роли
`api_analyst` достаточно прав только на представления, без доступа к таблицам.

| Представление | Назначение | Строк |
|---|---|---:|
| `v_vendor_directory` | Справочник вендоров: статус, число продуктов и публичных продуктов, число активных подписок, менеджеры одной строкой. | 9 |
| `v_product_catalog` | Каталог API: продукт, вендор и его статус, число эндпоинтов, число активных планов, минимальная цена. | 14 |
| `v_active_subscriptions` | Действующие подписки (active и trial) с приложением, вендором, продуктом, планом, ценой и числом активных ключей. | 21 |
| `v_quota_status` | Состояние квот: лимит, расход, остаток, процент и светофор (ok / warning / exceeded). | 126 |
| `v_quota_breaches` | Только превышения квот — рабочий список для биллинга и поддержки. | 40 |
| `v_endpoint_performance` | Качество эндпоинтов за последние 30 дней журнала: вызовы, средняя и максимальная задержка, доля ошибок, трафик. | 40 |
| `v_vendor_lifecycle` | Жизненный цикл вендора: текущий статус, дата последнего перехода, сколько дней в статусе, кто и почему перевёл. | 9 |

## Примеры использования

### `v_vendor_directory`

Справочник вендоров: статус, число продуктов и публичных продуктов, число активных подписок, менеджеры одной строкой.

```sql
SELECT * FROM v_vendor_directory LIMIT 5;
```

| vendor_id | vendor_code | vendor_name | country_code | status_code | status_name | onboarded_at | products_total | products_public | active_subscriptions | managers |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | NWX | NordWeather Analytics | FI | active | Активен | 2024-02-05 | 3 | 3 | 7 | Егор Морозов, Дмитрий Орлов, Татьяна… |
| 2 | HMD | Helsinki Mobility Data | FI | active | Активен | 2024-03-18 | 2 | 2 | 5 | Дмитрий Орлов |
| 3 | ARCPAY | Arctic Payments | EE | active | Активен | 2024-05-22 | 3 | 3 | 4 | Егор Морозов, Ирина Смирнова, Татьян… |
| 4 | SIBLOG | Siberia Logistics API | RU | suspended | Приостановлен | 2024-07-01 | 2 | 2 | 0 | Ирина Смирнова |
| 5 | MEDSCAN | MedScan Imaging | DE | active | Активен | 2024-09-09 | 1 | 1 | 2 | Дмитрий Орлов |

*Всего строк в представлении: 9.*

### `v_product_catalog`

Каталог API: продукт, вендор и его статус, число эндпоинтов, число активных планов, минимальная цена.

```sql
SELECT * FROM v_product_catalog LIMIT 5;
```

| product_id | product_code | product_name | version | category | vendor_id | vendor_name | vendor_status | is_public | published_at | endpoints_total | active_plans | min_monthly_price |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | NWX-FORECAST | Weather Forecast API | v2 | weather | 1 | NordWeather Analytics | active | 1 | 2024-02-10 12:00:00 | 4 | 2 | 0.0 |
| 2 | NWX-ALERTS | Weather Alerts API | v1 | weather | 1 | NordWeather Analytics | active | 1 | 2024-04-02 12:00:00 | 3 | 2 | 0.0 |
| 3 | NWX-CLIMATE | Historical Climate API | v1 | climate | 1 | NordWeather Analytics | active | 1 | 2024-06-15 12:00:00 | 2 | 2 | 0.0 |
| 4 | HMD-TRANSIT | Transit Realtime API | v1 | mobility | 2 | Helsinki Mobility Data | active | 1 | 2024-03-25 12:00:00 | 3 | 2 | 0.0 |
| 5 | HMD-JOURNEY | Journey Planner API | v2 | mobility | 2 | Helsinki Mobility Data | active | 1 | 2024-05-06 12:00:00 | 3 | 2 | 0.0 |

*Всего строк в представлении: 14.*

### `v_active_subscriptions`

Действующие подписки (active и trial) с приложением, вендором, продуктом, планом, ценой и числом активных ключей.

```sql
SELECT * FROM v_active_subscriptions LIMIT 5;
```

| subscription_id | app_id | app_name | company | vendor_name | product_name | version | plan_id | plan_name | monthly_price | rate_limit_per_sec | status | starts_on | ends_on | active_keys |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | Aurora Dashboard | Nordic Insights Oy | NordWeather Analytics | Weather Forecast API | v2 | 1 | Free | 0.0 | 5 | active | 2025-03-01 | NULL | 1 |
| 2 | 1 | Aurora Dashboard | Nordic Insights Oy | NordWeather Analytics | Weather Forecast API | v2 | 2 | Business | 149.0 | 50 | active | 2025-06-15 | NULL | 1 |
| 3 | 2 | RouteWise | RouteWise Ltd | Helsinki Mobility Data | Journey Planner API | v2 | 10 | Business | 219.0 | 50 | active | 2026-01-10 | NULL | 1 |
| 4 | 2 | RouteWise | RouteWise Ltd | Helsinki Mobility Data | Transit Realtime API | v1 | 7 | Free | 0.0 | 5 | active | 2025-11-05 | NULL | 1 |
| 5 | 3 | PayLink Checkout | PayLink AB | Arctic Payments | Payments Initiation API | v3 | 12 | Business | 299.0 | 50 | active | 2025-09-01 | NULL | 1 |

*Всего строк в представлении: 21.*

### `v_quota_status`

Состояние квот: лимит, расход, остаток, процент и светофор (ok / warning / exceeded).

```sql
SELECT * FROM v_quota_status LIMIT 5;
```

| usage_id | subscription_id | app_name | vendor_name | product_name | plan_name | metric_code | metric_name | unit | quota_period | period_start | limit_value | used_value | remaining_value | usage_pct | quota_state |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | Aurora Dashboard | NordWeather Analytics | Weather Forecast API | Free | requests | Количество запросов | шт. | month | 2026-10-01 | 10000 | 8300 | 1700 | 83.0 | warning |
| 2 | 1 | Aurora Dashboard | NordWeather Analytics | Weather Forecast API | Free | bandwidth_mb | Трафик ответов | МБ | month | 2026-10-01 | 5000 | 5350 | 0 | 107.0 | exceeded |
| 3 | 1 | Aurora Dashboard | NordWeather Analytics | Weather Forecast API | Free | requests | Количество запросов | шт. | month | 2026-11-01 | 10000 | 10700 | 0 | 107.0 | exceeded |
| 4 | 1 | Aurora Dashboard | NordWeather Analytics | Weather Forecast API | Free | bandwidth_mb | Трафик ответов | МБ | month | 2026-11-01 | 5000 | 4800 | 200 | 96.0 | warning |
| 5 | 1 | Aurora Dashboard | NordWeather Analytics | Weather Forecast API | Free | requests | Количество запросов | шт. | month | 2026-12-01 | 10000 | 9600 | 400 | 96.0 | warning |

*Всего строк в представлении: 126.*

### `v_quota_breaches`

Только превышения квот — рабочий список для биллинга и поддержки.

```sql
SELECT * FROM v_quota_breaches LIMIT 5;
```

| subscription_id | app_name | vendor_name | product_name | plan_name | metric_code | period_start | limit_value | used_value | usage_pct |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Aurora Dashboard | NordWeather Analytics | Weather Forecast API | Free | bandwidth_mb | 2026-10-01 | 5000 | 5350 | 107.0 |
| 1 | Aurora Dashboard | NordWeather Analytics | Weather Forecast API | Free | requests | 2026-11-01 | 10000 | 10700 | 107.0 |
| 1 | Aurora Dashboard | NordWeather Analytics | Weather Forecast API | Free | bandwidth_mb | 2026-12-01 | 5000 | 6200 | 124.0 |
| 2 | Aurora Dashboard | NordWeather Analytics | Weather Forecast API | Business | requests | 2026-10-01 | 500000 | 620000 | 124.0 |
| 3 | RouteWise | Helsinki Mobility Data | Journey Planner API | Business | bandwidth_mb | 2026-10-01 | 250000 | 267500 | 107.0 |

*Всего строк в представлении: 40.*

### `v_endpoint_performance`

Качество эндпоинтов за последние 30 дней журнала: вызовы, средняя и максимальная задержка, доля ошибок, трафик.

```sql
SELECT * FROM v_endpoint_performance LIMIT 5;
```

| product_id | product_name | endpoint_id | http_method | path | calls | avg_latency_ms | max_latency_ms | error_rate_pct | response_bytes_total |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Weather Forecast API | 1 | GET | /v2/forecast | 34 | 212.1 | 2497 | 5.88 | 466560 |
| 1 | Weather Forecast API | 2 | GET | /v2/forecast/hourly | 24 | 111.8 | 239 | 4.17 | 311202 |
| 1 | Weather Forecast API | 3 | GET | /v2/locations/{locationId} | 33 | 168.8 | 1143 | 12.12 | 421420 |
| 1 | Weather Forecast API | 4 | GET | /v2/locations | 33 | 162.7 | 1258 | 21.21 | 407997 |
| 2 | Weather Alerts API | 5 | GET | /v1/alerts | 12 | 150.5 | 229 | 0.0 | 181673 |

*Всего строк в представлении: 40.*

### `v_vendor_lifecycle`

Жизненный цикл вендора: текущий статус, дата последнего перехода, сколько дней в статусе, кто и почему перевёл.

```sql
SELECT * FROM v_vendor_lifecycle LIMIT 5;
```

| vendor_id | vendor_code | vendor_name | status_code | status_name | is_terminal | status_since | days_in_status | changed_by_name | last_transition_reason |
|---|---|---|---|---|---|---|---|---|---|
| 1 | NWX | NordWeather Analytics | active | Активен | 0 | 2024-02-05 14:05:00 | 1045 | Егор Морозов | Аккредитация пройдена |
| 2 | HMD | Helsinki Mobility Data | active | Активен | 0 | 2024-03-18 16:20:00 | 1003 | Дмитрий Орлов | Аккредитация пройдена |
| 3 | ARCPAY | Arctic Payments | active | Активен | 0 | 2024-05-22 15:45:00 | 938 | Егор Морозов | Аккредитация пройдена |
| 4 | SIBLOG | Siberia Logistics API | suspended | Приостановлен | 0 | 2026-09-12 17:30:00 | 95 | Ирина Смирнова | Нарушение SLA: доступность ниже 97 % |
| 5 | MEDSCAN | MedScan Imaging | active | Активен | 0 | 2024-09-09 10:50:00 | 828 | Дмитрий Орлов | Аккредитация пройдена |

*Всего строк в представлении: 9.*

## Практическая польза

- **Скрывают сложность.** `v_quota_status` заменяет соединение шести таблиц одной
  строкой в запросе — аналитик пишет `SELECT * FROM v_quota_status`.
- **Дают единый источник расчёта.** Процент расхода и «светофор» считаются
  в одном месте, поэтому дашборд и биллинг не расходятся.
- **Упрощают права.** Можно выдать доступ к отчёту, не открывая таблицы
  с ключами и журналами.
- **Упрощают поддержку.** Изменение формулы (например, другой порог warning)
  выполняется в одном `CREATE OR REPLACE VIEW`, прикладной код не меняется.

## Ограничения и замечания

- Представление с `GROUP BY` работает как виртуальная таблица: на очень больших
  объёмах `v_endpoint_performance` лучше материализовать (summary-таблица по cron).
- `CREATE OR REPLACE VIEW` в MySQL не позволяет менять состав колонок местами;
  в скрипте сначала выполняется `DROP VIEW IF EXISTS`, затем создание заново.
- Права на представления выдаются ролям в файле `06_grants_mysql.sql`.
