# 5. SQL-запросы и результаты выполнения

Все запросы выполнены на демонстрационной базе (`sql/03_seed.sql`).
Ниже приведены текст запроса и **фактический результат** (первые строки; полное
число строк указано в подписи). Файл для запуска — `sql/05_queries.sql`.

> Демо-данные детерминированы, поэтому у вас должны получиться те же числа.
> Если сервер MySQL вернул другое количество строк — проверьте, что импортирован
> именно `sql/99_all_in_one.sql` (с тем же набором данных).

## Сводка

| № | Назначение | Строк в результате |
|---|---|---:|
| Q1 | Действующие вендоры (простая выборка, WHERE, ORDER BY) | 5 |
| Q2 | Каталог API с числом эндпоинтов (JOIN + LEFT JOIN + GROUP BY) | 14 |
| Q3 | Топ-5 продуктов по числу вызовов (агрегация по журналу) | 5 |
| Q4 | Подписки по статусам и MRR (GROUP BY + HAVING) | 4 |
| Q5 | Все вендоры и их активные подписки (LEFT JOIN, включая нули) | 9 |
| Q6 | Квоты декабря 2026: расход выше 90 % лимита | 16 |
| Q7 | Ключи действующих подписок (соединение трёх таблиц) | 20 |
| Q8 | Нагрузка по дням декабря (DATE + GROUP BY + CASE) | 15 |
| Q9 | История жизненного цикла вендоров (два JOIN на справочник) | 30 |
| Q10 | Вендоры с приостановками и архивированием (EXISTS) | 3 |
| Q11 | Продукты без вызовов (NOT EXISTS) | 1 |
| Q12 | Эндпоинты с ошибками (HAVING + LIMIT) | 10 |
| Q13 | Два самых популярных продукта каждого вендора (оконная функция) | 11 |
| Q14 | Сверка агрегата квоты с журналом вызовов | 10 |
| Q15 | MRR по вендорам (JOIN + агрегация) | 4 |

## Q1. Действующие вендоры (простая выборка, WHERE, ORDER BY)

```sql
SELECT v.code        AS vendor_code,
       v.name        AS vendor_name,
       v.country_code,
       vs.name       AS status_name,
       v.onboarded_at
FROM vendors v
JOIN vendor_statuses vs ON vs.status_id = v.current_status_id
WHERE vs.code = 'active'
ORDER BY v.name;
```

**Результат:** 5 строк(и).

| vendor_code | vendor_name | country_code | status_name | onboarded_at |
|---|---|---|---|---|
| ARCPAY | Arctic Payments | EE | Активен | 2024-05-22 |
| HMD | Helsinki Mobility Data | FI | Активен | 2024-03-18 |
| MEDSCAN | MedScan Imaging | DE | Активен | 2024-09-09 |
| NWX | NordWeather Analytics | FI | Активен | 2024-02-05 |
| TALKTEL | TalkTel Messaging | PL | Активен | 2024-11-14 |

*Показаны первые 5 строк(и).*

## Q2. Каталог API с числом эндпоинтов (JOIN + LEFT JOIN + GROUP BY)

```sql
SELECT p.code        AS product_code,
       p.name        AS product_name,
       p.version,
       p.category,
       v.name        AS vendor_name,
       vs.code       AS vendor_status,
       p.is_public,
       COUNT(e.endpoint_id) AS endpoints
FROM api_products p
JOIN vendors v          ON v.vendor_id = p.vendor_id
JOIN vendor_statuses vs ON vs.status_id = v.current_status_id
LEFT JOIN api_endpoints e ON e.product_id = p.product_id
GROUP BY p.product_id, p.code, p.name, p.version, p.category, v.name, vs.code, p.is_public
ORDER BY p.category, p.name;
```

**Результат:** 14 строк(и).

| product_code | product_name | version | category | vendor_name | vendor_status | is_public | endpoints |
|---|---|---|---|---|---|---|---|
| NWX-CLIMATE | Historical Climate API | v1 | climate | NordWeather Analytics | active | 1 | 2 |
| GRID-USAGE | Grid Consumption API | v1 | energy | GreenGrid Energy | review | 0 | 3 |
| ARCPAY-FXRATES | FX Rates API | v1 | finance | Arctic Payments | active | 1 | 3 |
| MEDSCAN-DICOM | DICOM Gateway API | v1 | healthcare | MedScan Imaging | active | 1 | 3 |
| SIBLOG-SHIP | Shipment Tracking API | v1 | logistics | Siberia Logistics API | suspended | 1 | 3 |
| SIBLOG-SLOTS | Warehouse Slots API | v1 | logistics | Siberia Logistics API | suspended | 1 | 3 |
| OLDFEED-QUOTES | Market Quotes API | v1 | market-data | OldFeed Market Data | deprecated | 0 | 3 |

*Показаны первые 7 строк(и).*

## Q3. Топ-5 продуктов по числу вызовов (агрегация по журналу)

```sql
SELECT p.name AS product_name,
       v.name AS vendor_name,
       COUNT(rl.log_id)            AS calls,
       ROUND(AVG(rl.latency_ms), 1) AS avg_latency_ms
FROM request_logs rl
JOIN api_endpoints e ON e.endpoint_id = rl.endpoint_id
JOIN api_products p  ON p.product_id = e.product_id
JOIN vendors v       ON v.vendor_id = p.vendor_id
GROUP BY p.product_id, p.name, v.name
ORDER BY calls DESC, product_name
LIMIT 5;
```

**Результат:** 5 строк(и).

| product_name | vendor_name | calls | avg_latency_ms |
|---|---|---|---|
| Transit Realtime API | Helsinki Mobility Data | 139 | 172.0 |
| Weather Forecast API | NordWeather Analytics | 124 | 168.0 |
| Historical Climate API | NordWeather Analytics | 109 | 113.6 |
| DICOM Gateway API | MedScan Imaging | 85 | 191.1 |
| Journey Planner API | Helsinki Mobility Data | 73 | 160.1 |

*Показаны первые 5 строк(и).*

## Q4. Подписки по статусам и MRR (GROUP BY + HAVING)

```sql
SELECT s.status,
       COUNT(*)                    AS subscriptions,
       SUM(pl.monthly_price)       AS mrr_eur,
       ROUND(AVG(pl.monthly_price), 2) AS avg_plan_price
FROM subscriptions s
JOIN plans pl ON pl.plan_id = s.plan_id
GROUP BY s.status
HAVING COUNT(*) >= 2
ORDER BY subscriptions DESC;
```

**Результат:** 4 строк(и).

| status | subscriptions | mrr_eur | avg_plan_price |
|---|---|---|---|
| active | 18 | 2021.0 | 112.28 |
| trial | 3 | 0.0 | 0.0 |
| suspended | 2 | 189.0 | 94.5 |
| expired | 2 | 89.0 | 44.5 |

*Показаны первые 4 строк(и).*

## Q5. Все вендоры и их активные подписки (LEFT JOIN, включая нули)

```sql
SELECT v.name AS vendor_name,
       vs.code AS vendor_status,
       COUNT(DISTINCT p.product_id)        AS products,
       COUNT(DISTINCT s.subscription_id)   AS active_subscriptions
FROM vendors v
JOIN vendor_statuses vs ON vs.status_id = v.current_status_id
LEFT JOIN api_products p  ON p.vendor_id = v.vendor_id
LEFT JOIN plans pl        ON pl.product_id = p.product_id
LEFT JOIN subscriptions s ON s.plan_id = pl.plan_id AND s.status = 'active'
GROUP BY v.vendor_id, v.name, vs.code
ORDER BY active_subscriptions DESC, vendor_name;
```

**Результат:** 9 строк(и).

| vendor_name | vendor_status | products | active_subscriptions |
|---|---|---|---|
| NordWeather Analytics | active | 3 | 7 |
| Helsinki Mobility Data | active | 2 | 5 |
| Arctic Payments | active | 3 | 4 |
| MedScan Imaging | active | 1 | 2 |
| GreenGrid Energy | review | 1 | 0 |
| Legacy Maps Service | archived | 0 | 0 |
| OldFeed Market Data | deprecated | 1 | 0 |

*Показаны первые 7 строк(и).*

## Q6. Квоты декабря 2026: расход выше 90 % лимита

```sql
SELECT a.name  AS app_name,
       p.name  AS product_name,
       m.code  AS metric_code,
       qu.period_start,
       pq.limit_value,
       qu.used_value,
       ROUND(qu.used_value / pq.limit_value * 100, 1) AS usage_pct
FROM quota_usage qu
JOIN plan_quotas pq  ON pq.quota_id = qu.quota_id
JOIN metrics m       ON m.metric_id = pq.metric_id
JOIN subscriptions s ON s.subscription_id = qu.subscription_id
JOIN plans pl        ON pl.plan_id = s.plan_id
JOIN api_products p  ON p.product_id = pl.product_id
JOIN consumer_apps a ON a.app_id = s.app_id
WHERE qu.period_start = '2026-12-01'
  AND qu.used_value >= pq.limit_value * 0.9
ORDER BY usage_pct DESC, app_name;
```

**Результат:** 16 строк(и).

| app_name | product_name | metric_code | period_start | limit_value | used_value | usage_pct |
|---|---|---|---|---|---|---|
| Aurora Dashboard | Weather Forecast API | bandwidth_mb | 2026-12-01 | 5000 | 6200 | 124.0 |
| FleetOps | Warehouse Slots API | requests | 2026-12-01 | 10000 | 12400 | 124.0 |
| PayLink Checkout | Account Information API | requests | 2026-12-01 | 500000 | 620000 | 124.0 |
| Radiology Portal | DICOM Gateway API | requests | 2026-12-01 | 500000 | 620000 | 124.0 |
| RouteWise | Journey Planner API | bandwidth_mb | 2026-12-01 | 250000 | 310000 | 124.0 |
| ColdChain Monitor | Shipment Tracking API | bandwidth_mb | 2026-12-01 | 250000 | 275000 | 110.0 |
| SmsNotify | SMS Gateway API | bandwidth_mb | 2026-12-01 | 5000 | 5500 | 110.0 |

*Показаны первые 7 строк(и).*

## Q7. Ключи действующих подписок (соединение трёх таблиц)

```sql
SELECT k.key_id,
       k.key_prefix,
       a.name   AS app_name,
       p.name   AS product_name,
       s.status AS subscription_status,
       k.is_active,
       k.last_used_at
FROM api_keys k
JOIN subscriptions s ON s.subscription_id = k.subscription_id
JOIN consumer_apps a ON a.app_id = s.app_id
JOIN plans pl        ON pl.plan_id = s.plan_id
JOIN api_products p  ON p.product_id = pl.product_id
WHERE s.status IN ('active', 'trial')
ORDER BY a.name, k.key_id
LIMIT 20;
```

**Результат:** 20 строк(и).

| key_id | key_prefix | app_name | product_name | subscription_status | is_active | last_used_at |
|---|---|---|---|---|---|---|
| 1 | ak_live_0001 | Aurora Dashboard | Weather Forecast API | active | 1 | 2026-12-15 21:58:00 |
| 2 | ak_live_0002 | Aurora Dashboard | Weather Forecast API | active | 1 | 2026-12-15 21:51:00 |
| 3 | ak_live_0003 | Aurora Dashboard | Weather Forecast API | active | 0 | NULL |
| 23 | ak_test_0023 | Aurora Dashboard | Transit Realtime API | trial | 1 | 2026-12-15 19:24:00 |
| 18 | ak_live_0018 | CityPulse | Journey Planner API | active | 1 | 2026-12-15 19:59:00 |
| 19 | ak_live_0019 | CityPulse | Weather Forecast API | active | 1 | 2026-12-15 19:52:00 |
| 17 | ak_test_0017 | FleetOps | Warehouse Slots API | trial | 1 | 2026-12-15 20:06:00 |

*Показаны первые 7 строк(и).*

## Q8. Нагрузка по дням декабря (DATE + GROUP BY + CASE)

```sql
SELECT DATE(rl.requested_at) AS log_date,
       COUNT(*)              AS calls,
       SUM(CASE WHEN rl.status_code >= 400 THEN 1 ELSE 0 END) AS errors,
       ROUND(AVG(rl.latency_ms), 1) AS avg_latency_ms,
       SUM(rl.response_bytes)       AS traffic_bytes
FROM request_logs rl
WHERE rl.requested_at >= '2026-12-01'
  AND rl.requested_at <  '2027-01-01'
GROUP BY DATE(rl.requested_at)
ORDER BY log_date;
```

**Результат:** 15 строк(и).

| log_date | calls | errors | avg_latency_ms | traffic_bytes |
|---|---|---|---|---|
| 2026-12-01 | 66 | 10 | 165.4 | 705197 |
| 2026-12-02 | 48 | 3 | 130.2 | 653742 |
| 2026-12-03 | 65 | 12 | 260.8 | 717283 |
| 2026-12-04 | 88 | 12 | 121.6 | 1065185 |
| 2026-12-05 | 61 | 3 | 115.0 | 748013 |
| 2026-12-06 | 58 | 2 | 127.4 | 789916 |
| 2026-12-07 | 60 | 7 | 113.2 | 629724 |

*Показаны первые 7 строк(и).*

## Q9. История жизненного цикла вендоров (два JOIN на справочник)

```sql
SELECT v.name AS vendor_name,
       COALESCE(fs.name, '—') AS from_status,
       ts.name                AS to_status,
       u.full_name            AS changed_by,
       h.changed_at,
       h.reason
FROM vendor_status_history h
JOIN vendors v            ON v.vendor_id = h.vendor_id
LEFT JOIN vendor_statuses fs ON fs.status_id = h.from_status_id
JOIN vendor_statuses ts      ON ts.status_id = h.to_status_id
LEFT JOIN users u            ON u.user_id = h.changed_by
ORDER BY h.changed_at, h.history_id;
```

**Результат:** 30 строк(и).

| vendor_name | from_status | to_status | changed_by | changed_at | reason |
|---|---|---|---|---|---|
| Legacy Maps Service | — | Черновик | Дмитрий Орлов | 2019-05-20 09:00:00 | Регистрация вендора |
| Legacy Maps Service | Черновик | На проверке | Дмитрий Орлов | 2019-06-01 10:10:00 | Документы поданы на аккредитацию |
| Legacy Maps Service | На проверке | Активен | Дмитрий Орлов | 2019-06-20 11:30:00 | Аккредитация пройдена |
| OldFeed Market Data | — | Черновик | Ирина Смирнова | 2021-03-01 09:00:00 | Регистрация вендора |
| OldFeed Market Data | Черновик | На проверке | Ирина Смирнова | 2021-03-15 10:30:00 | Документы поданы на аккредитацию |
| OldFeed Market Data | На проверке | Активен | Ирина Смирнова | 2021-04-01 12:00:00 | Аккредитация пройдена |
| NordWeather Analytics | — | Черновик | Егор Морозов | 2024-01-15 10:15:00 | Регистрация вендора |

*Показаны первые 7 строк(и).*

## Q10. Вендоры с приостановками и архивированием (EXISTS)

```sql
SELECT v.name AS vendor_name,
       vs.name AS current_status,
       (SELECT COUNT(*)
          FROM vendor_status_history h2
          JOIN vendor_statuses st2 ON st2.status_id = h2.to_status_id
         WHERE h2.vendor_id = v.vendor_id
           AND st2.code IN ('suspended', 'deprecated', 'archived')) AS lifecycle_events
FROM vendors v
JOIN vendor_statuses vs ON vs.status_id = v.current_status_id
WHERE EXISTS (
        SELECT 1
          FROM vendor_status_history h
          JOIN vendor_statuses st ON st.status_id = h.to_status_id
         WHERE h.vendor_id = v.vendor_id
           AND st.code IN ('suspended', 'deprecated', 'archived')
      )
ORDER BY lifecycle_events DESC, vendor_name;
```

**Результат:** 3 строк(и).

| vendor_name | current_status | lifecycle_events |
|---|---|---|
| Legacy Maps Service | Архив | 2 |
| OldFeed Market Data | Выводится из эксплуатации | 1 |
| Siberia Logistics API | Приостановлен | 1 |

*Показаны первые 3 строк(и).*

## Q11. Продукты без вызовов (NOT EXISTS)

```sql
SELECT p.code AS product_code,
       p.name AS product_name,
       v.name AS vendor_name,
       p.is_public
FROM api_products p
JOIN vendors v ON v.vendor_id = p.vendor_id
WHERE NOT EXISTS (
        SELECT 1
          FROM request_logs rl
          JOIN api_endpoints e ON e.endpoint_id = rl.endpoint_id
         WHERE e.product_id = p.product_id
           AND rl.requested_at >= '2026-12-01'
      )
ORDER BY p.name;
```

**Результат:** 1 строк(и).

| product_code | product_name | vendor_name | is_public |
|---|---|---|---|
| OLDFEED-QUOTES | Market Quotes API | OldFeed Market Data | 0 |

*Показаны первые 1 строк(и).*

## Q12. Эндпоинты с ошибками (HAVING + LIMIT)

```sql
SELECT p.name AS product_name,
       e.http_method,
       e.path,
       COUNT(*) AS calls,
       SUM(CASE WHEN rl.status_code >= 400 THEN 1 ELSE 0 END) AS errors,
       ROUND(100 * SUM(CASE WHEN rl.status_code >= 400 THEN 1 ELSE 0 END) / COUNT(*), 2) AS error_rate_pct,
       ROUND(AVG(rl.latency_ms), 1) AS avg_latency_ms
FROM request_logs rl
JOIN api_endpoints e ON e.endpoint_id = rl.endpoint_id
JOIN api_products p  ON p.product_id = e.product_id
GROUP BY p.product_id, p.name, e.endpoint_id, e.http_method, e.path
HAVING SUM(CASE WHEN rl.status_code >= 400 THEN 1 ELSE 0 END) >= 2
ORDER BY error_rate_pct DESC, calls DESC
LIMIT 10;
```

**Результат:** 10 строк(и).

| product_name | http_method | path | calls | errors | error_rate_pct | avg_latency_ms |
|---|---|---|---|---|---|---|
| Payments Initiation API | GET | /v3/payments/{paymentId} | 9 | 3 | 33.33 | 325.2 |
| SMS Gateway API | POST | /v1/senders | 9 | 3 | 33.33 | 115.2 |
| Account Information API | GET | /v2/accounts/{accountId}/transactions | 18 | 5 | 27.78 | 175.2 |
| Account Information API | GET | /v2/accounts/{accountId} | 11 | 3 | 27.27 | 124.0 |
| Payments Initiation API | POST | /v3/payments | 8 | 2 | 25.0 | 283.0 |
| Journey Planner API | GET | /v2/disruptions | 23 | 5 | 21.74 | 130.0 |
| Weather Forecast API | GET | /v2/locations | 33 | 7 | 21.21 | 162.7 |

*Показаны первые 7 строк(и).*

## Q13. Два самых популярных продукта каждого вендора (оконная функция)

```sql
SELECT t.vendor_name, t.product_name, t.calls, t.rn
FROM (
    SELECT v.name AS vendor_name,
           p.name AS product_name,
           COUNT(rl.log_id) AS calls,
           ROW_NUMBER() OVER (PARTITION BY v.vendor_id ORDER BY COUNT(rl.log_id) DESC) AS rn
    FROM request_logs rl
    JOIN api_endpoints e ON e.endpoint_id = rl.endpoint_id
    JOIN api_products p  ON p.product_id = e.product_id
    JOIN vendors v       ON v.vendor_id = p.vendor_id
    GROUP BY v.vendor_id, v.name, p.product_id, p.name
) t
WHERE t.rn <= 2
ORDER BY t.vendor_name, t.rn;
```

**Результат:** 11 строк(и).

| vendor_name | product_name | calls | rn |
|---|---|---|---|
| Arctic Payments | FX Rates API | 69 | 1 |
| Arctic Payments | Account Information API | 48 | 2 |
| GreenGrid Energy | Grid Consumption API | 41 | 1 |
| Helsinki Mobility Data | Transit Realtime API | 139 | 1 |
| Helsinki Mobility Data | Journey Planner API | 73 | 2 |
| MedScan Imaging | DICOM Gateway API | 85 | 1 |
| NordWeather Analytics | Weather Forecast API | 124 | 1 |

*Показаны первые 7 строк(и).*

## Q14. Сверка агрегата квоты с журналом вызовов

```sql
SELECT s.subscription_id,
       a.name  AS app_name,
       qu.used_value              AS quota_used,
       COUNT(rl.log_id)           AS logs_count,
       ROUND(COUNT(rl.log_id) / qu.used_value * 100, 3) AS logs_coverage_pct
FROM quota_usage qu
JOIN plan_quotas pq  ON pq.quota_id = qu.quota_id
JOIN metrics m       ON m.metric_id = pq.metric_id
JOIN subscriptions s ON s.subscription_id = qu.subscription_id
JOIN consumer_apps a ON a.app_id = s.app_id
LEFT JOIN api_keys k     ON k.subscription_id = s.subscription_id
LEFT JOIN request_logs rl ON rl.api_key_id = k.key_id
                          AND rl.requested_at >= '2026-12-01'
                          AND rl.requested_at <  '2027-01-01'
WHERE qu.period_start = '2026-12-01'
  AND m.code = 'requests'
GROUP BY s.subscription_id, a.name, qu.used_value
ORDER BY qu.used_value DESC, s.subscription_id
LIMIT 10;
```

**Результат:** 10 строк(и).

| subscription_id | app_name | quota_used | logs_count | logs_coverage_pct |
|---|---|---|---|---|
| 6 | PayLink Checkout | 620000 | 48 | 0.008 |
| 10 | Radiology Portal | 620000 | 39 | 0.006 |
| 3 | RouteWise | 480000 | 35 | 0.007 |
| 8 | ColdChain Monitor | 450000 | 37 | 0.008 |
| 19 | PayLink Checkout | 415000 | 38 | 0.009 |
| 23 | QuantDesk | 355000 | 32 | 0.009 |
| 24 | FleetOps | 290000 | 41 | 0.014 |

*Показаны первые 7 строк(и).*

## Q15. MRR по вендорам (JOIN + агрегация)

```sql
SELECT v.name AS vendor_name,
       COUNT(s.subscription_id) AS paid_subscriptions,
       SUM(pl.monthly_price)    AS mrr_eur
FROM subscriptions s
JOIN plans pl       ON pl.plan_id = s.plan_id
JOIN api_products p ON p.product_id = pl.product_id
JOIN vendors v      ON v.vendor_id = p.vendor_id
WHERE s.status = 'active'
  AND pl.monthly_price > 0
GROUP BY v.vendor_id, v.name
ORDER BY mrr_eur DESC;
```

**Результат:** 4 строк(и).

| vendor_name | paid_subscriptions | mrr_eur |
|---|---|---|
| MedScan Imaging | 2 | 698.0 |
| Arctic Payments | 3 | 647.0 |
| Helsinki Mobility Data | 2 | 398.0 |
| NordWeather Analytics | 2 | 278.0 |

*Показаны первые 4 строк(и).*

## Q16. Демонстрация DML: регистрация вендора и смена статуса

Запрос выполняется в транзакции и **завершается `ROLLBACK`**, поэтому демо-данные
не меняются. Проверка в конце возвращает 0 строк — транзакция действительно
откатилась.

```sql
START TRANSACTION;

INSERT INTO vendors (code, name, legal_name, country_code, website, contact_email,
                     current_status_id, onboarded_at)
VALUES ('DEMOVND', 'Demo Vendor Oy', 'Demo Vendor Oy', 'FI', 'https://demo.example',
        'onboarding@demo.example',
        (SELECT status_id FROM vendor_statuses WHERE code = 'draft'), CURRENT_DATE);

SET @new_vendor_id = LAST_INSERT_ID();

INSERT INTO vendor_status_history (vendor_id, from_status_id, to_status_id, changed_by, reason)
VALUES (@new_vendor_id,
        (SELECT status_id FROM vendor_statuses WHERE code = 'draft'),
        (SELECT status_id FROM vendor_statuses WHERE code = 'review'),
        2, 'Документы поданы на аккредитацию');

UPDATE vendors
   SET current_status_id = (SELECT status_id FROM vendor_statuses WHERE code = 'review')
 WHERE vendor_id = @new_vendor_id;

ROLLBACK;
```

## Как выполнить в phpMyAdmin

1. Выберите базу `api_platform` в левом дереве.
2. Вкладка **SQL** → вставьте запрос → **«Вперёд»**.
3. Для скриншота слайда 9 удобно выполнить Q6 или Q3 — результат наглядный,
   а сам запрос остаётся виден в верхней части страницы.
