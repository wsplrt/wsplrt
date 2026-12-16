-- =====================================================================
--  Файл: 06_grants_mysql.sql — распределение прав доступа
--  СУБД: MySQL 8.0 (синтаксис ролей MySQL 8)
--  Для XAMPP/MariaDB используйте 07_grants_mariadb.sql
--
--  Принцип минимальных привилегий:
--    api_admin          — полный доступ (DBA)
--    api_catalog_manager— ведение вендоров, продуктов, планов и квот
--    api_support        — чтение + точечные UPDATE (ключи, алерты, подписки)
--    api_billing        — тарифы, квоты, расход; без доступа к ключам
--    api_analyst        — только SELECT на представления (v_*)
--    api_auditor        — только чтение журналов, часть колонок request_logs
-- =====================================================================

USE api_platform;

-- ---------------------------------------------------------------------
-- 1. Роли уровня БД
-- ---------------------------------------------------------------------
CREATE ROLE IF NOT EXISTS
    'api_admin',
    'api_catalog_manager',
    'api_support',
    'api_billing',
    'api_analyst',
    'api_auditor';

-- ---------------------------------------------------------------------
-- 2. api_admin — полный доступ к схеме
-- ---------------------------------------------------------------------
GRANT ALL PRIVILEGES ON api_platform.* TO 'api_admin';

-- ---------------------------------------------------------------------
-- 3. api_catalog_manager — жизненный цикл вендоров и каталог API
-- ---------------------------------------------------------------------
GRANT SELECT ON api_platform.* TO 'api_catalog_manager';

GRANT INSERT, UPDATE, DELETE ON api_platform.vendors               TO 'api_catalog_manager';
GRANT INSERT, UPDATE, DELETE ON api_platform.vendor_managers       TO 'api_catalog_manager';
GRANT INSERT, UPDATE, DELETE ON api_platform.vendor_status_history TO 'api_catalog_manager';
GRANT INSERT, UPDATE, DELETE ON api_platform.vendor_reviews        TO 'api_catalog_manager';
GRANT INSERT, UPDATE, DELETE ON api_platform.api_products          TO 'api_catalog_manager';
GRANT INSERT, UPDATE, DELETE ON api_platform.api_endpoints         TO 'api_catalog_manager';
GRANT INSERT, UPDATE, DELETE ON api_platform.plans                 TO 'api_catalog_manager';
GRANT INSERT, UPDATE, DELETE ON api_platform.plan_quotas           TO 'api_catalog_manager';

-- Менеджер вендоров не может удалять вендоров с подписками:
-- удаление ограничено внешними ключами (ON DELETE RESTRICT) на уровне схемы.

-- ---------------------------------------------------------------------
-- 4. api_support — диагностика, но без удаления данных
-- ---------------------------------------------------------------------
GRANT SELECT ON api_platform.* TO 'api_support';

GRANT UPDATE (is_active, revoked_at, last_used_at, expires_at)
    ON api_platform.api_keys TO 'api_support';
GRANT UPDATE (is_resolved) ON api_platform.quota_alerts TO 'api_support';
GRANT UPDATE (status, ends_on) ON api_platform.subscriptions TO 'api_support';
GRANT UPDATE (status) ON api_platform.consumer_apps TO 'api_support';

-- Пример отзыва «лишней» привилегии: удаление ключей поддержке не нужно
GRANT DELETE ON api_platform.api_keys TO 'api_support';
REVOKE DELETE ON api_platform.api_keys FROM 'api_support';

-- ---------------------------------------------------------------------
-- 5. api_billing — тарифы, квоты и сверхлимитное потребление
-- ---------------------------------------------------------------------
GRANT SELECT ON api_platform.plans        TO 'api_billing';
GRANT SELECT ON api_platform.plan_quotas  TO 'api_billing';
GRANT SELECT ON api_platform.metrics      TO 'api_billing';
GRANT SELECT ON api_platform.subscriptions TO 'api_billing';
GRANT SELECT ON api_platform.consumer_apps TO 'api_billing';
GRANT SELECT ON api_platform.quota_usage  TO 'api_billing';
GRANT SELECT ON api_platform.quota_alerts TO 'api_billing';
GRANT SELECT ON api_platform.api_products TO 'api_billing';
GRANT SELECT ON api_platform.vendors      TO 'api_billing';

GRANT UPDATE (monthly_price, is_active) ON api_platform.plans       TO 'api_billing';
GRANT UPDATE (limit_value, overage_price) ON api_platform.plan_quotas TO 'api_billing';
GRANT INSERT, UPDATE ON api_platform.quota_usage TO 'api_billing';

-- ---------------------------------------------------------------------
-- 6. api_analyst — только представления (никаких базовых таблиц)
-- ---------------------------------------------------------------------
GRANT SELECT ON api_platform.v_vendor_directory     TO 'api_analyst';
GRANT SELECT ON api_platform.v_product_catalog      TO 'api_analyst';
GRANT SELECT ON api_platform.v_active_subscriptions TO 'api_analyst';
GRANT SELECT ON api_platform.v_quota_status         TO 'api_analyst';
GRANT SELECT ON api_platform.v_quota_breaches       TO 'api_analyst';
GRANT SELECT ON api_platform.v_endpoint_performance TO 'api_analyst';
GRANT SELECT ON api_platform.v_vendor_lifecycle     TO 'api_analyst';

-- ---------------------------------------------------------------------
-- 7. api_auditor — чтение журналов; часть колонок request_logs
--    (client_ip, request_bytes, response_bytes скрыты — персональные данные)
-- ---------------------------------------------------------------------
GRANT SELECT ON api_platform.vendor_status_history TO 'api_auditor';
GRANT SELECT ON api_platform.vendor_reviews        TO 'api_auditor';
GRANT SELECT ON api_platform.subscriptions         TO 'api_auditor';
GRANT SELECT ON api_platform.v_vendor_lifecycle    TO 'api_auditor';

GRANT SELECT (log_id, api_key_id, endpoint_id, requested_at, status_code, latency_ms)
    ON api_platform.request_logs TO 'api_auditor';

-- ---------------------------------------------------------------------
-- 8. Учётные записи БД и назначение ролей
--    ПАРОЛИ ДЕМОНСТРАЦИОННЫЕ — на реальном стенде обязательно сменить!
-- ---------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'api_admin'@'localhost'           IDENTIFIED BY 'ApiAdmin#2026';
CREATE USER IF NOT EXISTS 'api_catalog_manager'@'localhost' IDENTIFIED BY 'ApiCatalog#2026';
CREATE USER IF NOT EXISTS 'api_support'@'localhost'         IDENTIFIED BY 'ApiSupport#2026';
CREATE USER IF NOT EXISTS 'api_billing'@'localhost'         IDENTIFIED BY 'ApiBilling#2026';
CREATE USER IF NOT EXISTS 'api_analyst'@'localhost'         IDENTIFIED BY 'ApiAnalyst#2026';
CREATE USER IF NOT EXISTS 'api_auditor'@'localhost'         IDENTIFIED BY 'ApiAuditor#2026';

GRANT 'api_admin'           TO 'api_admin'@'localhost';
GRANT 'api_catalog_manager' TO 'api_catalog_manager'@'localhost';
GRANT 'api_support'         TO 'api_support'@'localhost';
GRANT 'api_billing'         TO 'api_billing'@'localhost';
GRANT 'api_analyst'         TO 'api_analyst'@'localhost';
GRANT 'api_auditor'         TO 'api_auditor'@'localhost';

SET DEFAULT ROLE ALL TO 'api_admin'@'localhost';
SET DEFAULT ROLE ALL TO 'api_catalog_manager'@'localhost';
SET DEFAULT ROLE ALL TO 'api_support'@'localhost';
SET DEFAULT ROLE ALL TO 'api_billing'@'localhost';
SET DEFAULT ROLE ALL TO 'api_analyst'@'localhost';
SET DEFAULT ROLE ALL TO 'api_auditor'@'localhost';

FLUSH PRIVILEGES;

-- ---------------------------------------------------------------------
-- 9. Проверка выданных прав
-- ---------------------------------------------------------------------
SHOW GRANTS FOR 'api_admin'@'localhost';
SHOW GRANTS FOR 'api_catalog_manager'@'localhost';
SHOW GRANTS FOR 'api_support'@'localhost';
SHOW GRANTS FOR 'api_billing'@'localhost';
SHOW GRANTS FOR 'api_analyst'@'localhost';
SHOW GRANTS FOR 'api_auditor'@'localhost';
