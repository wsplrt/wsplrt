-- ЕДИНЫЙ ИМПОРТ В phpMyAdmin: MySQL >= 8.0.16, новая пустая БД.
-- Структура + учебные данные + VIEW. Роли импортируются ОТДЕЛЬНО.
-- Сгенерирован tools/build.py. Источники: sql/01_schema.sql — sql/03_views.sql.

-- MySQL >= 8.0.16. Импортировать в НОВУЮ пустую БД api_key_registry.
-- Не удаляет существующие данные. Повторный импорт структуры намеренно завершится ошибкой.
SET NAMES utf8mb4;
SET SESSION sql_mode = 'STRICT_TRANS_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION,ONLY_FULL_GROUP_BY';
CREATE DATABASE IF NOT EXISTS api_key_registry CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE api_key_registry;

CREATE TABLE companies (
    company_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    registration_code VARCHAR(32) NOT NULL UNIQUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB COMMENT='Компании — потребители API';

CREATE TABLE employees (
    employee_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    company_id BIGINT UNSIGNED NOT NULL,
    full_name VARCHAR(160) NOT NULL,
    email VARCHAR(254) NOT NULL UNIQUE,
    CONSTRAINT fk_employee_company FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB COMMENT='Контактные лица, не учётные записи MySQL';

CREATE TABLE applications (
    application_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    company_id BIGINT UNSIGNED NOT NULL,
    name VARCHAR(120) NOT NULL,
    description VARCHAR(500),
    UNIQUE KEY uq_application_name (company_id, name),
    CONSTRAINT fk_application_company FOREIGN KEY (company_id) REFERENCES companies(company_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE application_members (
    application_id BIGINT UNSIGNED NOT NULL,
    employee_id BIGINT UNSIGNED NOT NULL,
    responsibility ENUM('owner','developer','billing','support') NOT NULL DEFAULT 'developer',
    PRIMARY KEY (application_id, employee_id),
    CONSTRAINT fk_member_application FOREIGN KEY (application_id) REFERENCES applications(application_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_member_employee FOREIGN KEY (employee_id) REFERENCES employees(employee_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB COMMENT='Связь M:N между приложениями и сотрудниками';

CREATE TABLE vendors (
    vendor_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(160) NOT NULL UNIQUE,
    website VARCHAR(255)
) ENGINE=InnoDB;

CREATE TABLE api_products (
    product_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    vendor_id BIGINT UNSIGNED NOT NULL,
    name VARCHAR(120) NOT NULL,
    base_url VARCHAR(255) NOT NULL,
    UNIQUE KEY uq_product_name (vendor_id, name),
    CONSTRAINT fk_product_vendor FOREIGN KEY (vendor_id) REFERENCES vendors(vendor_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE api_endpoints (
    endpoint_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    product_id BIGINT UNSIGNED NOT NULL,
    http_method ENUM('GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS') NOT NULL,
    path VARCHAR(255) NOT NULL,
    UNIQUE KEY uq_endpoint (product_id, http_method, path),
    CONSTRAINT fk_endpoint_product FOREIGN KEY (product_id) REFERENCES api_products(product_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE subscription_statuses (
    status_id SMALLINT UNSIGNED PRIMARY KEY,
    code VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
    name VARCHAR(80) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE key_statuses (
    key_status_id SMALLINT UNSIGNED PRIMARY KEY,
    code VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
    name VARCHAR(80) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE quota_metrics (
    metric_id SMALLINT UNSIGNED PRIMARY KEY,
    code VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
    name VARCHAR(80) NOT NULL,
    unit VARCHAR(32) NOT NULL
) ENGINE=InnoDB COMMENT='Например: requests / запросы';

CREATE TABLE plans (
    plan_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    product_id BIGINT UNSIGNED NOT NULL,
    name VARCHAR(100) NOT NULL,
    monthly_price DECIMAL(12,2) NOT NULL,
    currency CHAR(3) CHARACTER SET ascii NOT NULL DEFAULT 'RUB',
    UNIQUE KEY uq_plan_name (product_id, name),
    CONSTRAINT chk_plan_price CHECK (monthly_price >= 0),
    CONSTRAINT fk_plan_product FOREIGN KEY (product_id) REFERENCES api_products(product_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB COMMENT='Тариф; для изменения условий без пересчёта истории создаётся новая версия тарифа';

CREATE TABLE plan_quotas (
    plan_id BIGINT UNSIGNED NOT NULL,
    metric_id SMALLINT UNSIGNED NOT NULL,
    limit_value BIGINT NOT NULL,
    overage_unit_price DECIMAL(12,4) NOT NULL DEFAULT 0,
    PRIMARY KEY (plan_id, metric_id),
    CONSTRAINT chk_quota_limit CHECK (limit_value > 0),
    CONSTRAINT chk_overage_price CHECK (overage_unit_price >= 0),
    CONSTRAINT fk_quota_plan FOREIGN KEY (plan_id) REFERENCES plans(plan_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_quota_metric FOREIGN KEY (metric_id) REFERENCES quota_metrics(metric_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB COMMENT='Лимит на календарный месяц, общий для ключей подписки';

CREATE TABLE subscriptions (
    subscription_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    application_id BIGINT UNSIGNED NOT NULL,
    plan_id BIGINT UNSIGNED NOT NULL,
    status_id SMALLINT UNSIGNED NOT NULL,
    starts_on DATE NOT NULL,
    ends_on DATE NOT NULL,
    external_reference VARCHAR(120) UNIQUE,
    INDEX idx_subs_ends (ends_on),
    CONSTRAINT chk_subscription_dates CHECK (ends_on >= starts_on),
    CONSTRAINT fk_subscription_application FOREIGN KEY (application_id) REFERENCES applications(application_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_subscription_plan FOREIGN KEY (plan_id) REFERENCES plans(plan_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_subscription_status FOREIGN KEY (status_id) REFERENCES subscription_statuses(status_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB COMMENT='Дата окончания включительно; статус договора не заменяет проверку дат';

CREATE TABLE api_keys (
    key_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    subscription_id BIGINT UNSIGNED NOT NULL,
    key_status_id SMALLINT UNSIGNED NOT NULL,
    label VARCHAR(100) NOT NULL,
    environment ENUM('production','staging','development') NOT NULL DEFAULT 'production',
    key_fingerprint CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
    display_prefix VARCHAR(16) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_fingerprint CHECK (REGEXP_LIKE(key_fingerprint, '^[0-9a-f]{64}$', 'c')),
    CONSTRAINT fk_key_subscription FOREIGN KEY (subscription_id) REFERENCES subscriptions(subscription_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_key_status FOREIGN KEY (key_status_id) REFERENCES key_statuses(key_status_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB COMMENT='Только SHA-256 отпечаток, НЕ секрет. Оригинал хранится во внешнем хранилище секретов';

CREATE TABLE quota_usage (
    usage_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    subscription_id BIGINT UNSIGNED NOT NULL,
    metric_id SMALLINT UNSIGNED NOT NULL,
    period_start DATE NOT NULL,
    used_value BIGINT NOT NULL DEFAULT 0,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_usage_month (subscription_id, metric_id, period_start),
    CONSTRAINT chk_usage_month CHECK (DAYOFMONTH(period_start) = 1),
    CONSTRAINT chk_usage_value CHECK (used_value >= 0),
    CONSTRAINT fk_usage_subscription FOREIGN KEY (subscription_id) REFERENCES subscriptions(subscription_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_usage_metric FOREIGN KEY (metric_id) REFERENCES quota_metrics(metric_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB COMMENT='Авторитетный месячный счётчик провайдера; журнал запросов может быть неполным';

CREATE TABLE request_logs (
    request_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    key_id BIGINT UNSIGNED NOT NULL,
    endpoint_id BIGINT UNSIGNED NOT NULL,
    requested_at DATETIME(3) NOT NULL,
    http_status SMALLINT UNSIGNED NOT NULL,
    latency_ms BIGINT NOT NULL,
    INDEX idx_logs_time (requested_at),
    CONSTRAINT chk_log_status CHECK (http_status BETWEEN 100 AND 599),
    CONSTRAINT chk_log_latency CHECK (latency_ms >= 0),
    CONSTRAINT fk_log_key FOREIGN KEY (key_id) REFERENCES api_keys(key_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_log_endpoint FOREIGN KEY (endpoint_id) REFERENCES api_endpoints(endpoint_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB COMMENT='Без тел запросов и секретных заголовков';

CREATE TABLE subscription_status_history (
    history_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    subscription_id BIGINT UNSIGNED NOT NULL,
    status_id SMALLINT UNSIGNED NOT NULL,
    changed_by BIGINT UNSIGNED NOT NULL,
    changed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    comment VARCHAR(500),
    CONSTRAINT fk_history_subscription FOREIGN KEY (subscription_id) REFERENCES subscriptions(subscription_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_history_status FOREIGN KEY (status_id) REFERENCES subscription_statuses(status_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_history_employee FOREIGN KEY (changed_by) REFERENCES employees(employee_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB COMMENT='Историю пишет приложение в одной транзакции с изменением статуса';

CREATE TABLE alerts (
    alert_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    usage_id BIGINT UNSIGNED NOT NULL UNIQUE,
    assigned_to BIGINT UNSIGNED NULL,
    message VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at DATETIME NULL,
    CONSTRAINT chk_alert_dates CHECK (resolved_at IS NULL OR resolved_at >= created_at),
    CONSTRAINT fk_alert_usage FOREIGN KEY (usage_id) REFERENCES quota_usage(usage_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT fk_alert_employee FOREIGN KEY (assigned_to) REFERENCES employees(employee_id) ON DELETE RESTRICT ON UPDATE RESTRICT
) ENGINE=InnoDB COMMENT='Одно внутреннее оповещение о превышении на счётчик/месяц; не отправка email';

-- Ровно два триггера: проверяют наличие метрики в тарифе и создают оповещение.
-- Равенство лимиту НЕ считается превышением. Повторные UPDATE не дублируют оповещение.
DELIMITER $$
CREATE TRIGGER trg_usage_after_insert AFTER INSERT ON quota_usage
FOR EACH ROW
BEGIN
    DECLARE v_limit BIGINT DEFAULT NULL;
    SELECT pq.limit_value INTO v_limit
    FROM subscriptions s JOIN plan_quotas pq ON pq.plan_id = s.plan_id
    WHERE s.subscription_id = NEW.subscription_id AND pq.metric_id = NEW.metric_id;
    IF v_limit IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Metric is not included in the subscription plan';
    END IF;
    IF NEW.used_value > v_limit THEN
        INSERT INTO alerts (usage_id, message)
        VALUES (NEW.usage_id, 'Превышена месячная квота подписки');
    END IF;
END$$
CREATE TRIGGER trg_usage_after_update AFTER UPDATE ON quota_usage
FOR EACH ROW
BEGIN
    DECLARE v_limit BIGINT DEFAULT NULL;
    IF NEW.subscription_id <> OLD.subscription_id OR NEW.metric_id <> OLD.metric_id OR NEW.period_start <> OLD.period_start THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Usage identity is immutable; create a new monthly counter';
    END IF;
    SELECT pq.limit_value INTO v_limit
    FROM subscriptions s JOIN plan_quotas pq ON pq.plan_id = s.plan_id
    WHERE s.subscription_id = NEW.subscription_id AND pq.metric_id = NEW.metric_id;
    IF v_limit IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Metric is not included in the subscription plan';
    END IF;
    IF NEW.used_value > v_limit THEN
        INSERT INTO alerts (usage_id, message)
        VALUES (NEW.usage_id, 'Превышена месячная квота подписки')
        ON DUPLICATE KEY UPDATE usage_id = NEW.usage_id;
    END IF;
END$$
DELIMITER ;


-- Фиксированный учебный срез: 16 декабря 2026. Только вымышленные данные.
SET NAMES utf8mb4;
USE api_key_registry;
START TRANSACTION;
INSERT INTO companies (company_id, name, registration_code) VALUES
(1,'Север Маркет','DEMO-COMPANY-001'),(2,'Сибирь Логистика','DEMO-COMPANY-002');
INSERT INTO employees (employee_id, company_id, full_name, email) VALUES
(1,1,'Анна Иванова','anna@example.invalid'),(2,1,'Иван Петров','ivan@example.invalid'),
(3,2,'Мария Соколова','maria@example.invalid'),(4,2,'Алексей Смирнов','alex@example.invalid');
INSERT INTO applications (application_id, company_id, name, description) VALUES
(1,1,'Интернет-магазин','Оплата и доставка заказов'),(2,1,'Мобильное приложение','Клиентское приложение'),
(3,2,'Диспетчерская','Маршруты и прогноз погоды'),(4,2,'Личный кабинет','Отслеживание доставки');
INSERT INTO application_members VALUES (1,1,'owner'),(1,2,'developer'),(2,1,'billing'),(3,3,'owner'),(3,4,'developer'),(4,3,'support');
INSERT INTO vendors (vendor_id, name, website) VALUES
(1,'Demo Pay','https://pay.example.invalid'),(2,'Demo Weather','https://weather.example.invalid'),(3,'Demo Delivery','https://delivery.example.invalid');
INSERT INTO api_products (product_id, vendor_id, name, base_url) VALUES
(1,1,'Payments API','https://pay.example.invalid/v1'),(2,2,'Weather API','https://weather.example.invalid/v1'),
(3,3,'Delivery API','https://delivery.example.invalid/v1');
INSERT INTO api_endpoints (endpoint_id, product_id, http_method, path) VALUES
(1,1,'POST','/payments'),(2,1,'GET','/payments/{id}'),(3,2,'GET','/forecast'),
(4,3,'POST','/shipments'),(5,3,'GET','/shipments/{id}');
INSERT INTO subscription_statuses VALUES (1,'active','Действует'),(2,'suspended','Приостановлена'),(3,'cancelled','Отменена');
INSERT INTO key_statuses VALUES (1,'active','Активен'),(2,'suspended','Приостановлен'),(3,'revoked','Отозван');
INSERT INTO quota_metrics VALUES (1,'requests','Количество запросов','запрос'),(2,'megabytes','Объём данных','МБ');
INSERT INTO plans (plan_id, product_id, name, monthly_price, currency) VALUES
(1,1,'Business v1',25000.00,'RUB'),(2,2,'Professional v1',9900.00,'RUB'),(3,3,'Enterprise v1',45000.00,'RUB');
INSERT INTO plan_quotas VALUES (1,1,10000,0.5000),(2,1,20000,0.0250),(3,1,50000,0.1000);
INSERT INTO subscriptions (subscription_id, application_id, plan_id, status_id, starts_on, ends_on, external_reference) VALUES
(1,1,1,1,'2026-01-01','2026-12-15','DEMO-SUB-001'),
(2,1,2,1,'2026-01-01','2026-12-20','DEMO-SUB-002'),
(3,1,3,1,'2026-01-01','2026-12-22','DEMO-SUB-003'),
(4,2,1,1,'2026-01-01','2026-12-25','DEMO-SUB-004'),
(5,2,2,1,'2026-01-01','2027-01-03','DEMO-SUB-005'),
(6,3,3,1,'2026-01-01','2027-01-10','DEMO-SUB-006'),
(7,3,2,1,'2026-01-01','2027-01-15','DEMO-SUB-007'),
(8,4,3,1,'2026-01-01','2027-01-20','DEMO-SUB-008'),
(9,4,2,1,'2026-01-01','2027-01-30','DEMO-SUB-009'),
(10,4,1,1,'2026-01-01','2027-02-10','DEMO-SUB-010');
-- SHA2 получает учебную метку, а не настоящий секретный ключ.
INSERT INTO api_keys (key_id, subscription_id, key_status_id, label, environment, key_fingerprint, display_prefix)
SELECT subscription_id, subscription_id, 1, CONCAT('Основной ключ ',subscription_id), 'production',
       SHA2(CONCAT('NOT-A-REAL-SECRET-DEMO-',subscription_id),256), CONCAT('demo_',subscription_id)
FROM subscriptions;
INSERT INTO api_keys (key_id, subscription_id, key_status_id, label, environment, key_fingerprint, display_prefix) VALUES
(11,2,1,'Резервный ключ','staging',SHA2('NOT-A-REAL-SECRET-DEMO-11',256),'demo_11'),
(12,4,3,'Старый отозванный ключ','development',SHA2('NOT-A-REAL-SECRET-DEMO-12',256),'demo_12');
INSERT INTO quota_usage (usage_id, subscription_id, metric_id, period_start, used_value)
SELECT s.subscription_id, s.subscription_id, 1, '2026-12-01',
       pq.limit_value * CASE s.subscription_id
           WHEN 1 THEN 5 WHEN 2 THEN 85 WHEN 3 THEN 95 WHEN 4 THEN 110 WHEN 5 THEN 90
           WHEN 6 THEN 99 WHEN 7 THEN 100 WHEN 8 THEN 79 WHEN 9 THEN 20 WHEN 10 THEN 40 END / 100
FROM subscriptions s JOIN plan_quotas pq ON pq.plan_id=s.plan_id AND pq.metric_id=1;
-- Вторая ветка демонстрации: превышение появляется именно при UPDATE (79 -> 101%).
UPDATE quota_usage u JOIN subscriptions s ON s.subscription_id=u.subscription_id
JOIN plan_quotas pq ON pq.plan_id=s.plan_id AND pq.metric_id=u.metric_id
SET u.used_value = pq.limit_value * 101 / 100 WHERE u.usage_id=8;
INSERT INTO request_logs (key_id, endpoint_id, requested_at, http_status, latency_ms) VALUES
(1,1,'2026-12-16 09:00:00.100',200,120),(1,2,'2026-12-16 09:00:01.100',200,85),
(2,3,'2026-12-16 09:01:00.000',200,90),(11,3,'2026-12-16 09:02:00.000',429,30),
(3,4,'2026-12-16 09:03:00.000',201,220),(3,5,'2026-12-16 09:04:00.000',500,900),
(4,1,'2026-12-16 09:05:00.000',200,140),(5,3,'2026-12-16 09:06:00.000',200,95),
(6,4,'2026-12-16 09:07:00.000',201,210),(7,3,'2026-12-16 09:08:00.000',503,1500),
(8,5,'2026-12-16 09:09:00.000',200,180),(9,3,'2026-12-16 09:10:00.000',200,92),
(10,1,'2026-12-16 09:11:00.000',200,130);
INSERT INTO subscription_status_history (subscription_id, status_id, changed_by, changed_at, comment)
SELECT s.subscription_id,1,CASE WHEN a.company_id=1 THEN 1 ELSE 3 END,'2026-01-01 10:00:00','Подписка оформлена'
FROM subscriptions s JOIN applications a ON a.application_id=s.application_id;
COMMIT;


SET NAMES utf8mb4;
USE api_key_registry;

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_product_catalog AS
SELECT v.vendor_id, v.name AS vendor_name, p.product_id, p.name AS product_name,
       p.base_url, pl.plan_id, pl.name AS plan_name, pl.monthly_price, pl.currency,
       m.code AS metric_code, m.unit, pq.limit_value, pq.overage_unit_price
FROM vendors v JOIN api_products p ON p.vendor_id=v.vendor_id
JOIN plans pl ON pl.product_id=p.product_id
JOIN plan_quotas pq ON pq.plan_id=pl.plan_id
JOIN quota_metrics m ON m.metric_id=pq.metric_id;

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_active_subscriptions AS
SELECT s.subscription_id, c.name AS company_name, a.name AS application_name,
       p.name AS product_name, pl.name AS plan_name, s.starts_on, s.ends_on
FROM subscriptions s JOIN subscription_statuses ss ON ss.status_id=s.status_id
JOIN applications a ON a.application_id=s.application_id
JOIN companies c ON c.company_id=a.company_id
JOIN plans pl ON pl.plan_id=s.plan_id JOIN api_products p ON p.product_id=pl.product_id
WHERE ss.code='active' AND CURDATE() BETWEEN s.starts_on AND s.ends_on;

-- Одна строка на подписку и метрику. Отсутствие счётчика = NULL, а не нулевой расход.
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_quota_status AS
SELECT s.subscription_id, m.metric_id, m.code AS metric_code, m.unit,
       CAST(DATE_FORMAT(CURDATE(),'%Y-%m-01') AS DATE) AS period_start,
       LAST_DAY(CURDATE()) AS period_end, pq.limit_value, u.used_value,
       GREATEST(pq.limit_value-u.used_value,0) AS remaining_value,
       ROUND(100.0*u.used_value/pq.limit_value,2) AS used_percent,
       CASE WHEN u.usage_id IS NULL THEN 'no_data'
            WHEN u.used_value>pq.limit_value THEN 'exceeded'
            WHEN u.used_value>=pq.limit_value*0.8 THEN 'warning' ELSE 'ok' END AS quota_state
FROM subscriptions s JOIN plan_quotas pq ON pq.plan_id=s.plan_id
JOIN quota_metrics m ON m.metric_id=pq.metric_id
LEFT JOIN quota_usage u ON u.subscription_id=s.subscription_id AND u.metric_id=pq.metric_id
  AND u.period_start=CAST(DATE_FORMAT(CURDATE(),'%Y-%m-01') AS DATE);

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_key_inventory AS
SELECT k.key_id, k.label, k.display_prefix, k.environment, ks.name AS key_status,
       s.subscription_id, a.name AS application_name, c.name AS company_name,
       p.name AS product_name, s.ends_on,
       CASE WHEN ks.code='active' AND ss.code='active' AND CURDATE() BETWEEN s.starts_on AND s.ends_on
            THEN 1 ELSE 0 END AS is_service_available
FROM api_keys k JOIN key_statuses ks ON ks.key_status_id=k.key_status_id
JOIN subscriptions s ON s.subscription_id=k.subscription_id
JOIN subscription_statuses ss ON ss.status_id=s.status_id
JOIN applications a ON a.application_id=s.application_id JOIN companies c ON c.company_id=a.company_id
JOIN plans pl ON pl.plan_id=s.plan_id JOIN api_products p ON p.product_id=pl.product_id;

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_renewal_queue AS
SELECT s.subscription_id, c.name AS company_name, a.name AS application_name,
       p.name AS product_name, s.ends_on, DATEDIFF(s.ends_on,CURDATE()) AS days_left,
       LAST_DAY(CURDATE()) AS quota_period_end,
       q.max_used_percent, q.missing_counters,
       CASE WHEN s.ends_on<CURDATE() THEN 'overdue'
            WHEN q.max_used_percent>=80 THEN 'top_up'
            WHEN q.missing_counters>0 THEN 'check_data' ELSE 'plan' END AS action_code
FROM subscriptions s JOIN subscription_statuses ss ON ss.status_id=s.status_id
JOIN applications a ON a.application_id=s.application_id JOIN companies c ON c.company_id=a.company_id
JOIN plans pl ON pl.plan_id=s.plan_id JOIN api_products p ON p.product_id=pl.product_id
JOIN (SELECT subscription_id, MAX(used_percent) AS max_used_percent,
             SUM(quota_state='no_data') AS missing_counters FROM v_quota_status GROUP BY subscription_id) q
  ON q.subscription_id=s.subscription_id
WHERE ss.code IN ('active','suspended') AND s.starts_on<=CURDATE()
  AND s.ends_on<=DATE_ADD(CURDATE(),INTERVAL 60 DAY);

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_quota_exceedances AS
SELECT s.subscription_id, u.usage_id, m.code AS metric_code, u.period_start, LAST_DAY(u.period_start) AS period_end,
       pq.limit_value, u.used_value, u.used_value-pq.limit_value AS over_limit,
       ROUND((u.used_value-pq.limit_value)*pq.overage_unit_price,2) AS estimated_overage_cost,
       pl.currency
FROM quota_usage u JOIN subscriptions s ON s.subscription_id=u.subscription_id
JOIN plans pl ON pl.plan_id=s.plan_id
JOIN plan_quotas pq ON pq.plan_id=s.plan_id AND pq.metric_id=u.metric_id
JOIN quota_metrics m ON m.metric_id=u.metric_id
WHERE u.used_value>pq.limit_value;

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_endpoint_quality AS
SELECT e.endpoint_id, p.name AS product_name, e.http_method, e.path,
       COUNT(l.request_id) AS request_count,
       ROUND(AVG(l.latency_ms),2) AS avg_latency_ms,
       ROUND(100.0*SUM(CASE WHEN l.http_status>=500 THEN 1 ELSE 0 END)/NULLIF(COUNT(l.request_id),0),2) AS server_error_percent
FROM api_endpoints e JOIN api_products p ON p.product_id=e.product_id
LEFT JOIN request_logs l ON l.endpoint_id=e.endpoint_id
GROUP BY e.endpoint_id,p.name,e.http_method,e.path;

CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_subscription_costs AS
SELECT s.subscription_id, a.company_id, a.name AS application_name, pl.monthly_price, pl.currency,
       ss.code AS subscription_status, s.starts_on, s.ends_on
FROM subscriptions s JOIN applications a ON a.application_id=s.application_id
JOIN plans pl ON pl.plan_id=s.plan_id JOIN subscription_statuses ss ON ss.status_id=s.status_id;
