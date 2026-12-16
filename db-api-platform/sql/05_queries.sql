-- =====================================================================
--  Файл: 05_queries.sql — SQL-запросы к БД api_platform
--  15 аналитических запросов + демонстрация DML с ROLLBACK.
--  Запускать в phpMyAdmin на вкладке SQL (или по одному запросу).
--  Все запросы можно выполнять на демо-данных из 03_seed.sql.
-- =====================================================================

USE api_platform;

-- =====================================================================
-- Q1. Простая выборка с WHERE и ORDER BY:
--     действующие (accepted) вендоры платформы
-- =====================================================================
SELECT v.code        AS vendor_code,
       v.name        AS vendor_name,
       v.country_code,
       vs.name       AS status_name,
       v.onboarded_at
FROM vendors v
JOIN vendor_statuses vs ON vs.status_id = v.current_status_id
WHERE vs.code = 'active'
ORDER BY v.name;

-- =====================================================================
-- Q2. Каталог API: JOIN пяти таблиц + LEFT JOIN и подсчёт эндпоинтов
-- =====================================================================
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

-- =====================================================================
-- Q3. Топ-5 продуктов по количеству вызовов (агрегация + JOIN журнала)
-- =====================================================================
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

-- =====================================================================
-- Q4. Распределение подписок по статусам + MRR (GROUP BY / HAVING)
-- =====================================================================
SELECT s.status,
       COUNT(*)                    AS subscriptions,
       SUM(pl.monthly_price)       AS mrr_eur,
       ROUND(AVG(pl.monthly_price), 2) AS avg_plan_price
FROM subscriptions s
JOIN plans pl ON pl.plan_id = s.plan_id
GROUP BY s.status
HAVING COUNT(*) >= 2
ORDER BY subscriptions DESC;

-- =====================================================================
-- Q5. Все вендоры и число их активных подписок (LEFT JOIN, в т.ч. 0)
-- =====================================================================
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

-- =====================================================================
-- Q6. Квоты декабря 2026: расход выше 90 % лимита
-- =====================================================================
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

-- =====================================================================
-- Q7. API-ключи действующих подписок (JOIN трёх таблиц)
-- =====================================================================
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

-- =====================================================================
-- Q8. Нагрузка по дням декабря 2026 (DATE + GROUP BY)
-- =====================================================================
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

-- =====================================================================
-- Q9. История жизненного цикла вендоров (два JOIN на справочник статусов)
-- =====================================================================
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

-- =====================================================================
-- Q10. Вендоры, у которых были приостановка / вывод / архив (EXISTS)
-- =====================================================================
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

-- =====================================================================
-- Q11. Продукты без вызовов в декабре 2026 (NOT EXISTS) —
--      кандидаты на вывод из эксплуатации
-- =====================================================================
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

-- =====================================================================
-- Q12. Эндпоинты с ошибками (агрегация + HAVING + LIMIT)
-- =====================================================================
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

-- =====================================================================
-- Q13. Оконная функция: два самых популярных продукта каждого вендора
--      (MySQL 8.0 / MariaDB 10.2+)
-- =====================================================================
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

-- =====================================================================
-- Q14. Сверка агрегата квоты «requests» за декабрь с журналом вызовов.
--      Журнал request_logs хранит выборочное окно (15 дней, ~900 строк),
--      поэтому запрос показывает, какая доля потребления подтверждена
--      детальными логами (контроль полноты телеметрии).
-- =====================================================================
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

-- =====================================================================
-- Q15. Выручка (MRR) по вендорам от платных активных подписок
-- =====================================================================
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

-- =====================================================================
-- Q16. Демонстрация DML: регистрация нового вендора и перевод
--      в статус «На проверке». Завершается ROLLBACK, чтобы не
--      изменить демонстрационные данные.
-- =====================================================================
START TRANSACTION;

INSERT INTO vendors (code, name, legal_name, country_code, website, contact_email,
                     current_status_id, onboarded_at)
VALUES ('DEMOVND', 'Demo Vendor Oy', 'Demo Vendor Oy', 'FI', 'https://demo.example',
        'onboarding@demo.example',
        (SELECT status_id FROM vendor_statuses WHERE code = 'draft'),
        CURRENT_DATE);

SET @new_vendor_id = LAST_INSERT_ID();

INSERT INTO vendor_status_history (vendor_id, from_status_id, to_status_id, changed_by, reason)
VALUES (@new_vendor_id,
        (SELECT status_id FROM vendor_statuses WHERE code = 'draft'),
        (SELECT status_id FROM vendor_statuses WHERE code = 'review'),
        2, 'Документы поданы на аккредитацию');

UPDATE vendors
   SET current_status_id = (SELECT status_id FROM vendor_statuses WHERE code = 'review')
 WHERE vendor_id = @new_vendor_id;

SELECT v.vendor_id, v.code, v.name, vs.code AS status_code, vs.name AS status_name
FROM vendors v
JOIN vendor_statuses vs ON vs.status_id = v.current_status_id
WHERE v.vendor_id = @new_vendor_id;

ROLLBACK;

-- Проверка, что транзакция откатилась: 0 строк
SELECT COUNT(*) AS demo_vendor_rows FROM vendors WHERE code = 'DEMOVND';
