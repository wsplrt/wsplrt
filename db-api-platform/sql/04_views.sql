-- =====================================================================
--  Файл: 04_views.sql — представления (Views)
--  Назначение: скрыть сложные JOIN от прикладного кода и аналитиков,
--  выдать роли api_analyst доступ только к представлениям.
--  SQL SECURITY DEFINER: представление выполняется с правами владельца,
--  поэтому аналитику не нужны права на базовые таблицы.
-- =====================================================================

USE api_platform;

DROP VIEW IF EXISTS v_quota_breaches;
DROP VIEW IF EXISTS v_quota_status;
DROP VIEW IF EXISTS v_endpoint_performance;
DROP VIEW IF EXISTS v_active_subscriptions;
DROP VIEW IF EXISTS v_product_catalog;
DROP VIEW IF EXISTS v_vendor_lifecycle;
DROP VIEW IF EXISTS v_vendor_directory;

-- ---------------------------------------------------------------------
-- V1. Справочник вендоров: статус, продукты, подписки, менеджеры
-- ---------------------------------------------------------------------
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_vendor_directory AS
SELECT
    v.vendor_id,
    v.code                                      AS vendor_code,
    v.name                                      AS vendor_name,
    v.country_code,
    vs.code                                     AS status_code,
    vs.name                                     AS status_name,
    v.onboarded_at,
    (SELECT COUNT(*) FROM api_products p
      WHERE p.vendor_id = v.vendor_id)          AS products_total,
    (SELECT COUNT(*) FROM api_products p
      WHERE p.vendor_id = v.vendor_id
        AND p.is_public = 1)                    AS products_public,
    (SELECT COUNT(*)
       FROM subscriptions s
       JOIN plans pl       ON pl.plan_id = s.plan_id
       JOIN api_products p ON p.product_id = pl.product_id
      WHERE p.vendor_id = v.vendor_id
        AND s.status = 'active')                AS active_subscriptions,
    (SELECT GROUP_CONCAT(u.full_name ORDER BY u.full_name SEPARATOR ', ')
       FROM vendor_managers vm
       JOIN users u ON u.user_id = vm.user_id
      WHERE vm.vendor_id = v.vendor_id)         AS managers
FROM vendors v
JOIN vendor_statuses vs ON vs.status_id = v.current_status_id;

-- ---------------------------------------------------------------------
-- V2. Каталог API-продуктов с агрегатами каталога
-- ---------------------------------------------------------------------
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_product_catalog AS
SELECT
    p.product_id,
    p.code                                       AS product_code,
    p.name                                       AS product_name,
    p.version,
    p.category,
    v.vendor_id,
    v.name                                       AS vendor_name,
    vs.code                                      AS vendor_status,
    p.is_public,
    p.published_at,
    (SELECT COUNT(*) FROM api_endpoints e
      WHERE e.product_id = p.product_id)         AS endpoints_total,
    (SELECT COUNT(*) FROM plans pl
      WHERE pl.product_id = p.product_id
        AND pl.is_active = 1)                    AS active_plans,
    (SELECT MIN(pl.monthly_price) FROM plans pl
      WHERE pl.product_id = p.product_id
        AND pl.is_active = 1)                    AS min_monthly_price
FROM api_products p
JOIN vendors v         ON v.vendor_id = p.vendor_id
JOIN vendor_statuses vs ON vs.status_id = v.current_status_id;

-- ---------------------------------------------------------------------
-- V3. Действующие подписки (active/trial) — витрина для поддержки
-- ---------------------------------------------------------------------
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_active_subscriptions AS
SELECT
    s.subscription_id,
    a.app_id,
    a.name                                       AS app_name,
    a.company,
    v.name                                       AS vendor_name,
    p.name                                       AS product_name,
    p.version,
    pl.plan_id,
    pl.name                                      AS plan_name,
    pl.monthly_price,
    pl.rate_limit_per_sec,
    s.status,
    s.starts_on,
    s.ends_on,
    (SELECT COUNT(*) FROM api_keys k
      WHERE k.subscription_id = s.subscription_id
        AND k.is_active = 1)                     AS active_keys
FROM subscriptions s
JOIN consumer_apps a ON a.app_id = s.app_id
JOIN plans pl        ON pl.plan_id = s.plan_id
JOIN api_products p  ON p.product_id = pl.product_id
JOIN vendors v       ON v.vendor_id = p.vendor_id
WHERE s.status IN ('active', 'trial');

-- ---------------------------------------------------------------------
-- V4. Состояние квот: лимит, расход, остаток, процент, светофор
-- ---------------------------------------------------------------------
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_quota_status AS
SELECT
    qu.usage_id,
    qu.subscription_id,
    a.name                                       AS app_name,
    v.name                                       AS vendor_name,
    p.name                                       AS product_name,
    pl.name                                      AS plan_name,
    m.code                                       AS metric_code,
    m.name                                       AS metric_name,
    m.unit,
    pq.quota_period,
    qu.period_start,
    pq.limit_value,
    qu.used_value,
    GREATEST(CAST(pq.limit_value AS SIGNED) - CAST(qu.used_value AS SIGNED), 0) AS remaining_value,
    ROUND(qu.used_value / pq.limit_value * 100, 1)                              AS usage_pct,
    CASE
        WHEN qu.used_value >= pq.limit_value THEN 'exceeded'
        WHEN qu.used_value >= pq.limit_value * 0.8 THEN 'warning'
        ELSE 'ok'
    END                                          AS quota_state
FROM quota_usage qu
JOIN plan_quotas pq   ON pq.quota_id = qu.quota_id
JOIN metrics m        ON m.metric_id = pq.metric_id
JOIN subscriptions s  ON s.subscription_id = qu.subscription_id
JOIN plans pl         ON pl.plan_id = s.plan_id
JOIN api_products p   ON p.product_id = pl.product_id
JOIN vendors v        ON v.vendor_id = p.vendor_id
JOIN consumer_apps a  ON a.app_id = s.app_id;

-- ---------------------------------------------------------------------
-- V5. Превышения квот (для биллинга и автоматических уведомлений)
-- ---------------------------------------------------------------------
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_quota_breaches AS
SELECT
    qs.subscription_id,
    qs.app_name,
    qs.vendor_name,
    qs.product_name,
    qs.plan_name,
    qs.metric_code,
    qs.period_start,
    qs.limit_value,
    qs.used_value,
    qs.usage_pct
FROM v_quota_status qs
WHERE qs.quota_state = 'exceeded';

-- ---------------------------------------------------------------------
-- V6. Качество эндпоинтов за последние 30 дней журнала
-- ---------------------------------------------------------------------
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_endpoint_performance AS
SELECT
    p.product_id,
    p.name                                       AS product_name,
    e.endpoint_id,
    e.http_method,
    e.path,
    COUNT(*)                                     AS calls,
    ROUND(AVG(rl.latency_ms), 1)                 AS avg_latency_ms,
    MAX(rl.latency_ms)                           AS max_latency_ms,
    ROUND(100 * SUM(CASE WHEN rl.status_code >= 400 THEN 1 ELSE 0 END) / COUNT(*), 2)
                                                 AS error_rate_pct,
    SUM(rl.response_bytes)                       AS response_bytes_total
FROM request_logs rl
JOIN api_endpoints e ON e.endpoint_id = rl.endpoint_id
JOIN api_products p  ON p.product_id = e.product_id
WHERE rl.requested_at >= (
        SELECT DATE_SUB(MAX(l2.requested_at), INTERVAL 30 DAY)
          FROM request_logs l2
      )
GROUP BY p.product_id, p.name, e.endpoint_id, e.http_method, e.path;

-- ---------------------------------------------------------------------
-- V7. Жизненный цикл вендора: текущий статус и последний переход
-- ---------------------------------------------------------------------
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_vendor_lifecycle AS
SELECT
    v.vendor_id,
    v.code                                       AS vendor_code,
    v.name                                       AS vendor_name,
    vs.code                                      AS status_code,
    vs.name                                      AS status_name,
    vs.is_terminal,
    h.changed_at                                 AS status_since,
    DATEDIFF(CURRENT_DATE, h.changed_at)         AS days_in_status,
    u.full_name                                  AS changed_by_name,
    h.reason                                     AS last_transition_reason
FROM vendors v
JOIN vendor_statuses vs ON vs.status_id = v.current_status_id
LEFT JOIN (
    SELECT vendor_id, MAX(history_id) AS last_history_id
    FROM vendor_status_history
    GROUP BY vendor_id
) lh ON lh.vendor_id = v.vendor_id
LEFT JOIN vendor_status_history h ON h.history_id = lh.last_history_id
LEFT JOIN users u ON u.user_id = h.changed_by;
