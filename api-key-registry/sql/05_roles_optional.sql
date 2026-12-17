-- ОТДЕЛЬНЫЙ необязательный импорт под администратором MySQL.
-- CREATE ROLE и GRANT требуют серверных привилегий; обычный хостинг может их не давать.
-- Пользователи и пароли НЕ создаются. Роли сами по себе не дают доступ, пока их не назначат пользователю.
USE api_key_registry;
CREATE ROLE IF NOT EXISTS 'akr_admin', 'akr_catalog', 'akr_support', 'akr_billing', 'akr_analyst', 'akr_auditor';

-- Администратор только этой БД, без глобального ALL ON *.* и без GRANT OPTION.
GRANT ALL PRIVILEGES ON api_key_registry.* TO 'akr_admin';

GRANT SELECT,INSERT,UPDATE ON api_key_registry.vendors TO 'akr_catalog';
GRANT SELECT,INSERT,UPDATE ON api_key_registry.api_products TO 'akr_catalog';
GRANT SELECT,INSERT,UPDATE ON api_key_registry.api_endpoints TO 'akr_catalog';
GRANT SELECT ON api_key_registry.v_product_catalog TO 'akr_catalog';

GRANT SELECT (subscription_id,status_id,ends_on) ON api_key_registry.subscriptions TO 'akr_support';
GRANT UPDATE (status_id,ends_on) ON api_key_registry.subscriptions TO 'akr_support';
GRANT INSERT (subscription_id,status_id,changed_by,comment) ON api_key_registry.subscription_status_history TO 'akr_support';
GRANT SELECT ON api_key_registry.subscription_statuses TO 'akr_support';
GRANT SELECT ON api_key_registry.v_key_inventory TO 'akr_support';
GRANT SELECT ON api_key_registry.v_renewal_queue TO 'akr_support';
GRANT SELECT ON api_key_registry.v_quota_status TO 'akr_support';

GRANT SELECT ON api_key_registry.plans TO 'akr_billing';
GRANT SELECT ON api_key_registry.plan_quotas TO 'akr_billing';
GRANT UPDATE (monthly_price,currency) ON api_key_registry.plans TO 'akr_billing';
GRANT UPDATE (limit_value,overage_unit_price) ON api_key_registry.plan_quotas TO 'akr_billing';
GRANT SELECT ON api_key_registry.v_subscription_costs TO 'akr_billing';
GRANT SELECT ON api_key_registry.v_quota_exceedances TO 'akr_billing';

-- Аналитик: только восемь явно перечисленных VIEW; таблицы и отпечатки ключей закрыты.
GRANT SELECT ON api_key_registry.v_product_catalog TO 'akr_analyst';
GRANT SELECT ON api_key_registry.v_active_subscriptions TO 'akr_analyst';
GRANT SELECT ON api_key_registry.v_quota_status TO 'akr_analyst';
GRANT SELECT ON api_key_registry.v_key_inventory TO 'akr_analyst';
GRANT SELECT ON api_key_registry.v_renewal_queue TO 'akr_analyst';
GRANT SELECT ON api_key_registry.v_quota_exceedances TO 'akr_analyst';
GRANT SELECT ON api_key_registry.v_endpoint_quality TO 'akr_analyst';
GRANT SELECT ON api_key_registry.v_subscription_costs TO 'akr_analyst';

GRANT SELECT ON api_key_registry.subscription_status_history TO 'akr_auditor';
GRANT SELECT ON api_key_registry.request_logs TO 'akr_auditor';
GRANT SELECT ON api_key_registry.subscription_statuses TO 'akr_auditor';
GRANT SELECT ON api_key_registry.v_key_inventory TO 'akr_auditor';
GRANT SELECT ON api_key_registry.v_endpoint_quality TO 'akr_auditor';

SHOW GRANTS FOR 'akr_admin';
SHOW GRANTS FOR 'akr_catalog';
SHOW GRANTS FOR 'akr_support';
SHOW GRANTS FOR 'akr_billing';
SHOW GRANTS FOR 'akr_analyst';
SHOW GRANTS FOR 'akr_auditor';
-- Назначение существующему пользователю выполняет администратор отдельно:
-- GRANT 'akr_analyst' TO 'реальный_пользователь'@'реальный_хост';
-- SET DEFAULT ROLE 'akr_analyst' TO 'реальный_пользователь'@'реальный_хост';
-- FLUSH PRIVILEGES после GRANT не требуется.
