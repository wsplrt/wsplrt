-- =====================================================================
--  ЕДИНЫЙ ФАЙЛ ИМПОРТА ДЛЯ phpMyAdmin
--  Проект: «База данных для платформы управления API, квотами
--           и жизненным циклом вендоров»
--
--  Как импортировать:
--    phpMyAdmin -> вкладка «Импорт» -> выбрать этот файл -> «Вперёд».
--    Скрипт сам создаёт БД api_platform (DROP + CREATE).
--
--  После импорта отдельно выполните (по желанию):
--    sql/05_queries.sql        — 15 SQL-запросов
--    sql/06_grants_mysql.sql   — роли и права (MySQL 8)
--    sql/07_grants_mariadb.sql — роли и права (MariaDB/XAMPP)
--
--  ВАЖНО: файл содержит DROP DATABASE api_platform.
-- =====================================================================

SET NAMES utf8mb4;


-- #####################################################################
-- #  1/4  СХЕМА (DDL, 18 таблиц)
-- #####################################################################

-- =====================================================================
--  Проект: «База данных для платформы управления API, квотами
--           и жизненным циклом вендоров»
--  СУБД:   MySQL 8.0 / MariaDB 10.4+   (phpMyAdmin)
--  Файл:   01_schema.sql — физическая модель (DDL), 18 таблиц
--  Кодировка: utf8mb4 / utf8mb4_unicode_ci
-- =====================================================================

SET NAMES utf8mb4;
SET time_zone = '+00:00';

-- ---------------------------------------------------------------------
-- 0. База данных
-- ---------------------------------------------------------------------
DROP DATABASE IF EXISTS api_platform;
CREATE DATABASE api_platform
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;
USE api_platform;

SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS quota_alerts;
DROP TABLE IF EXISTS quota_usage;
DROP TABLE IF EXISTS request_logs;
DROP TABLE IF EXISTS api_keys;
DROP TABLE IF EXISTS subscriptions;
DROP TABLE IF EXISTS consumer_apps;
DROP TABLE IF EXISTS plan_quotas;
DROP TABLE IF EXISTS plans;
DROP TABLE IF EXISTS api_endpoints;
DROP TABLE IF EXISTS api_products;
DROP TABLE IF EXISTS vendor_reviews;
DROP TABLE IF EXISTS vendor_status_history;
DROP TABLE IF EXISTS vendor_managers;
DROP TABLE IF EXISTS vendors;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS roles;
DROP TABLE IF EXISTS vendor_statuses;
DROP TABLE IF EXISTS metrics;

-- =====================================================================
-- 1. СПРАВОЧНИКИ (независимые сущности)
-- =====================================================================

-- 1.1 Роли сотрудников платформы --------------------------------------
CREATE TABLE roles (
    role_id     TINYINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code        VARCHAR(32)      NOT NULL,
    name        VARCHAR(80)      NOT NULL,
    description VARCHAR(255)     NULL,
    is_internal TINYINT(1)       NOT NULL DEFAULT 1 COMMENT '1 = сотрудник платформы, 0 = внешний пользователь',
    PRIMARY KEY (role_id),
    UNIQUE KEY uq_roles_code (code)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Роли пользователей платформы';

-- 1.2 Статусы жизненного цикла вендора --------------------------------
CREATE TABLE vendor_statuses (
    status_id   TINYINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code        VARCHAR(32)      NOT NULL,
    name        VARCHAR(80)      NOT NULL,
    description VARCHAR(255)     NULL,
    is_terminal TINYINT(1)       NOT NULL DEFAULT 0 COMMENT '1 = из статуса нельзя выйти',
    sort_order  SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (status_id),
    UNIQUE KEY uq_vendor_statuses_code (code)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Справочник статусов жизненного цикла вендора';

-- 1.3 Метрики квот -----------------------------------------------------
CREATE TABLE metrics (
    metric_id TINYINT UNSIGNED NOT NULL AUTO_INCREMENT,
    code      VARCHAR(32)      NOT NULL,
    name      VARCHAR(80)      NOT NULL,
    unit      VARCHAR(16)      NOT NULL,
    PRIMARY KEY (metric_id),
    UNIQUE KEY uq_metrics_code (code)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Справочник метрик, по которым считаются квоты';

-- =====================================================================
-- 2. ВЕНДОРЫ И ЖИЗНЕННЫЙ ЦИКЛ
-- =====================================================================

-- 2.1 Вендоры ----------------------------------------------------------
CREATE TABLE vendors (
    vendor_id         INT UNSIGNED      NOT NULL AUTO_INCREMENT,
    code              VARCHAR(32)       NOT NULL,
    name              VARCHAR(120)      NOT NULL,
    legal_name        VARCHAR(160)      NULL,
    country_code      CHAR(2)           NOT NULL,
    website           VARCHAR(160)      NULL,
    contact_email     VARCHAR(120)      NOT NULL,
    current_status_id TINYINT UNSIGNED  NOT NULL,
    onboarded_at      DATE              NULL,
    created_at        DATETIME          NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        DATETIME          NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (vendor_id),
    UNIQUE KEY uq_vendors_code (code),
    UNIQUE KEY uq_vendors_contact_email (contact_email),
    KEY idx_vendors_status (current_status_id),
    KEY idx_vendors_country (country_code),
    CONSTRAINT fk_vendors_status FOREIGN KEY (current_status_id)
        REFERENCES vendor_statuses (status_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Вендоры (поставщики API) — корневая сущность жизненного цикла';

-- 2.2 Пользователи платформы ------------------------------------------
CREATE TABLE users (
    user_id       INT UNSIGNED      NOT NULL AUTO_INCREMENT,
    email         VARCHAR(120)      NOT NULL,
    full_name     VARCHAR(120)      NOT NULL,
    password_hash VARCHAR(255)      NOT NULL COMMENT 'bcrypt/argon2, только хеш',
    role_id       TINYINT UNSIGNED  NOT NULL,
    is_active     TINYINT(1)        NOT NULL DEFAULT 1,
    created_at    DATETIME          NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id),
    UNIQUE KEY uq_users_email (email),
    KEY idx_users_role (role_id),
    CONSTRAINT fk_users_role FOREIGN KEY (role_id)
        REFERENCES roles (role_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Сотрудники платформы';

-- 2.3 Закрепление менеджеров за вендорами (M:N) ------------------------
CREATE TABLE vendor_managers (
    vendor_id    INT UNSIGNED NOT NULL,
    user_id      INT UNSIGNED NOT NULL,
    appointed_at DATE         NOT NULL,
    is_primary   TINYINT(1)   NOT NULL DEFAULT 0,
    PRIMARY KEY (vendor_id, user_id),
    KEY idx_vendor_managers_user (user_id),
    CONSTRAINT fk_vm_vendor FOREIGN KEY (vendor_id)
        REFERENCES vendors (vendor_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_vm_user FOREIGN KEY (user_id)
        REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'M:N — вендоры <-> менеджеры платформы';

-- 2.4 История переходов статусов вендора -------------------------------
CREATE TABLE vendor_status_history (
    history_id     BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT,
    vendor_id      INT UNSIGNED     NOT NULL,
    from_status_id TINYINT UNSIGNED NULL COMMENT 'NULL = первичная регистрация',
    to_status_id   TINYINT UNSIGNED NOT NULL,
    changed_by     INT UNSIGNED     NULL,
    changed_at     DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reason         VARCHAR(255)     NULL,
    PRIMARY KEY (history_id),
    KEY idx_vsh_vendor (vendor_id, changed_at),
    KEY idx_vsh_to_status (to_status_id),
    KEY idx_vsh_user (changed_by),
    CONSTRAINT fk_vsh_vendor FOREIGN KEY (vendor_id)
        REFERENCES vendors (vendor_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_vsh_from_status FOREIGN KEY (from_status_id)
        REFERENCES vendor_statuses (status_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_vsh_to_status FOREIGN KEY (to_status_id)
        REFERENCES vendor_statuses (status_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_vsh_user FOREIGN KEY (changed_by)
        REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Журнал жизненного цикла вендора (audit trail)';

-- 2.5 Проверки (аккредитация) вендора ----------------------------------
CREATE TABLE vendor_reviews (
    review_id   INT UNSIGNED NOT NULL AUTO_INCREMENT,
    vendor_id   INT UNSIGNED NOT NULL,
    reviewer_id INT UNSIGNED NULL,
    decision    ENUM('approved','rejected','changes_requested') NOT NULL,
    comments    VARCHAR(500) NULL,
    reviewed_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (review_id),
    KEY idx_vr_vendor (vendor_id, reviewed_at),
    KEY idx_vr_reviewer (reviewer_id),
    CONSTRAINT fk_vr_vendor FOREIGN KEY (vendor_id)
        REFERENCES vendors (vendor_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_vr_reviewer FOREIGN KEY (reviewer_id)
        REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Аккредитация вендора перед публикацией API';

-- =====================================================================
-- 3. КАТАЛОГ API
-- =====================================================================

-- 3.1 API-продукты -----------------------------------------------------
CREATE TABLE api_products (
    product_id   INT UNSIGNED NOT NULL AUTO_INCREMENT,
    vendor_id    INT UNSIGNED NOT NULL,
    code         VARCHAR(32)  NOT NULL,
    name         VARCHAR(120) NOT NULL,
    version      VARCHAR(16)  NOT NULL DEFAULT 'v1',
    category     VARCHAR(48)  NOT NULL,
    description  TEXT         NULL,
    is_public    TINYINT(1)   NOT NULL DEFAULT 1,
    published_at DATETIME     NULL,
    retired_at   DATETIME     NULL,
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (product_id),
    UNIQUE KEY uq_products_vendor_code_version (vendor_id, code, version),
    KEY idx_products_vendor (vendor_id),
    KEY idx_products_category (category),
    CONSTRAINT fk_products_vendor FOREIGN KEY (vendor_id)
        REFERENCES vendors (vendor_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT chk_products_dates CHECK (retired_at IS NULL OR published_at IS NULL OR retired_at >= published_at)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'API-продукты вендора';

-- 3.2 Эндпоинты продукта ----------------------------------------------
CREATE TABLE api_endpoints (
    endpoint_id  INT UNSIGNED NOT NULL AUTO_INCREMENT,
    product_id   INT UNSIGNED NOT NULL,
    http_method  ENUM('GET','POST','PUT','PATCH','DELETE') NOT NULL,
    path         VARCHAR(160) NOT NULL,
    summary      VARCHAR(200) NULL,
    is_deprecated TINYINT(1)  NOT NULL DEFAULT 0,
    PRIMARY KEY (endpoint_id),
    UNIQUE KEY uq_endpoint_product_method_path (product_id, http_method, path),
    KEY idx_endpoints_product (product_id),
    CONSTRAINT fk_endpoints_product FOREIGN KEY (product_id)
        REFERENCES api_products (product_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Эндпоинты API-продукта';

-- 3.3 Тарифные планы продукта -----------------------------------------
CREATE TABLE plans (
    plan_id             INT UNSIGNED     NOT NULL AUTO_INCREMENT,
    product_id          INT UNSIGNED     NOT NULL,
    code                VARCHAR(32)      NOT NULL,
    name                VARCHAR(80)      NOT NULL,
    monthly_price       DECIMAL(10,2)    NOT NULL DEFAULT 0.00,
    currency            CHAR(3)          NOT NULL DEFAULT 'EUR',
    rate_limit_per_sec  INT UNSIGNED     NOT NULL DEFAULT 10,
    is_active           TINYINT(1)       NOT NULL DEFAULT 1,
    PRIMARY KEY (plan_id),
    UNIQUE KEY uq_plans_product_code (product_id, code),
    KEY idx_plans_product (product_id),
    CONSTRAINT fk_plans_product FOREIGN KEY (product_id)
        REFERENCES api_products (product_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT chk_plans_price CHECK (monthly_price >= 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Тарифные планы API-продукта (без квот — квоты в plan_quotas)';

-- 3.4 Квоты тарифного плана -------------------------------------------
CREATE TABLE plan_quotas (
    quota_id      INT UNSIGNED     NOT NULL AUTO_INCREMENT,
    plan_id       INT UNSIGNED     NOT NULL,
    metric_id     TINYINT UNSIGNED NOT NULL,
    quota_period  ENUM('day','month') NOT NULL DEFAULT 'month',
    limit_value   BIGINT UNSIGNED  NOT NULL,
    overage_price DECIMAL(10,4)    NULL COMMENT 'цена за единицу сверх лимита',
    PRIMARY KEY (quota_id),
    UNIQUE KEY uq_plan_quotas (plan_id, metric_id, quota_period),
    KEY idx_plan_quotas_metric (metric_id),
    CONSTRAINT fk_pq_plan FOREIGN KEY (plan_id)
        REFERENCES plans (plan_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_pq_metric FOREIGN KEY (metric_id)
        REFERENCES metrics (metric_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT chk_plan_quotas_limit CHECK (limit_value > 0)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Квоты (лимиты) тарифного плана по метрикам';

-- =====================================================================
-- 4. ПОТРЕБИТЕЛИ, ПОДПИСКИ, КЛЮЧИ
-- =====================================================================

-- 4.1 Приложения-потребители ------------------------------------------
CREATE TABLE consumer_apps (
    app_id      INT UNSIGNED NOT NULL AUTO_INCREMENT,
    name        VARCHAR(120) NOT NULL,
    owner_email VARCHAR(120) NOT NULL,
    company     VARCHAR(120) NULL,
    status      ENUM('active','suspended','closed') NOT NULL DEFAULT 'active',
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (app_id),
    KEY idx_apps_status (status),
    KEY idx_apps_owner (owner_email)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Приложения-потребители API';

-- 4.2 Подписки (M:N: приложения <-> тарифные планы) -------------------
CREATE TABLE subscriptions (
    subscription_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    app_id          INT UNSIGNED NOT NULL,
    plan_id         INT UNSIGNED NOT NULL,
    status          ENUM('trial','active','suspended','cancelled','expired') NOT NULL DEFAULT 'trial',
    starts_on       DATE         NOT NULL,
    ends_on         DATE         NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (subscription_id),
    KEY idx_subs_app (app_id),
    KEY idx_subs_plan (plan_id),
    KEY idx_subs_status (status),
    CONSTRAINT fk_subs_app FOREIGN KEY (app_id)
        REFERENCES consumer_apps (app_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_subs_plan FOREIGN KEY (plan_id)
        REFERENCES plans (plan_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT chk_subs_dates CHECK (ends_on IS NULL OR ends_on >= starts_on)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Подписка приложения на тарифный план (разрешение M:N)';

-- 4.3 API-ключи --------------------------------------------------------
CREATE TABLE api_keys (
    key_id          INT UNSIGNED NOT NULL AUTO_INCREMENT,
    subscription_id INT UNSIGNED NOT NULL,
    key_prefix      VARCHAR(12)  NOT NULL COMMENT 'публичная часть ключа',
    key_hash        CHAR(64)     NOT NULL COMMENT 'SHA-256 от секретной части',
    label           VARCHAR(60)  NULL,
    is_active       TINYINT(1)   NOT NULL DEFAULT 1,
    expires_at      DATETIME     NULL,
    last_used_at    DATETIME     NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revoked_at      DATETIME     NULL,
    PRIMARY KEY (key_id),
    UNIQUE KEY uq_api_keys_hash (key_hash),
    KEY idx_api_keys_subscription (subscription_id),
    KEY idx_api_keys_active (is_active),
    CONSTRAINT fk_keys_subscription FOREIGN KEY (subscription_id)
        REFERENCES subscriptions (subscription_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT chk_keys_revoked CHECK (revoked_at IS NULL OR revoked_at >= created_at)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'API-ключи подписки (хранится только хеш)';

-- =====================================================================
-- 5. УЧЁТ КВОТ И ТРАФИКА
-- =====================================================================

-- 5.1 Агрегированный расход квот --------------------------------------
CREATE TABLE quota_usage (
    usage_id        BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT,
    subscription_id INT UNSIGNED     NOT NULL,
    quota_id        INT UNSIGNED     NOT NULL,
    period_start    DATE             NOT NULL COMMENT 'начало периода (день или 1-е число месяца)',
    used_value      BIGINT UNSIGNED  NOT NULL DEFAULT 0,
    updated_at      DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (usage_id),
    UNIQUE KEY uq_quota_usage (subscription_id, quota_id, period_start),
    KEY idx_quota_usage_quota (quota_id),
    KEY idx_quota_usage_period (period_start),
    CONSTRAINT fk_qu_usage_subscription FOREIGN KEY (subscription_id)
        REFERENCES subscriptions (subscription_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_qu_usage_quota FOREIGN KEY (quota_id)
        REFERENCES plan_quotas (quota_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Фактический расход квот по подпискам и периодам';

-- 5.2 Оповещения о пороге квоты ---------------------------------------
CREATE TABLE quota_alerts (
    alert_id        BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT,
    subscription_id INT UNSIGNED     NOT NULL,
    quota_id        INT UNSIGNED     NOT NULL,
    period_start    DATE             NOT NULL,
    threshold_pct   TINYINT UNSIGNED NOT NULL COMMENT '80 или 100',
    usage_value     BIGINT UNSIGNED  NOT NULL,
    triggered_at    DATETIME         NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_resolved     TINYINT(1)       NOT NULL DEFAULT 0,
    PRIMARY KEY (alert_id),
    UNIQUE KEY uq_quota_alerts (subscription_id, quota_id, period_start, threshold_pct),
    KEY idx_qa_subscription (subscription_id),
    KEY idx_qa_triggered (triggered_at),
    CONSTRAINT fk_qa_subscription FOREIGN KEY (subscription_id)
        REFERENCES subscriptions (subscription_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_qa_quota FOREIGN KEY (quota_id)
        REFERENCES plan_quotas (quota_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT chk_qa_threshold CHECK (threshold_pct IN (80,100))
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Оповещения о достижении порогов квоты (заполняется триггером)';

-- 5.3 Журнал запросов (сырые данные телеметрии) -----------------------
CREATE TABLE request_logs (
    log_id         BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT,
    api_key_id     INT UNSIGNED     NOT NULL,
    endpoint_id    INT UNSIGNED     NOT NULL,
    requested_at   DATETIME(3)      NOT NULL,
    status_code    SMALLINT UNSIGNED NOT NULL,
    latency_ms     SMALLINT UNSIGNED NOT NULL,
    request_bytes  INT UNSIGNED     NOT NULL DEFAULT 0,
    response_bytes INT UNSIGNED     NOT NULL DEFAULT 0,
    client_ip      VARCHAR(45)      NULL,
    PRIMARY KEY (log_id),
    KEY idx_logs_key_time (api_key_id, requested_at),
    KEY idx_logs_endpoint_time (endpoint_id, requested_at),
    KEY idx_logs_time (requested_at),
    KEY idx_logs_status (status_code),
    CONSTRAINT fk_logs_key FOREIGN KEY (api_key_id)
        REFERENCES api_keys (key_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_logs_endpoint FOREIGN KEY (endpoint_id)
        REFERENCES api_endpoints (endpoint_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT chk_logs_status CHECK (status_code BETWEEN 100 AND 599)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_unicode_ci
  COMMENT = 'Журнал вызовов API (кандидат на партиционирование по дате)';

SET FOREIGN_KEY_CHECKS = 1;


-- #####################################################################
-- #  2/4  ТРИГГЕРЫ КВОТ
-- #####################################################################

-- =====================================================================
--  Файл: 02_triggers.sql
--  Автоматизация управления квотами:
--    * при достижении 80 % лимита создаётся предупреждение;
--    * при достижении 100 % — оповещение о превышении.
--
--  Триггеры записаны одиночным оператором (без BEGIN ... END),
--  поэтому НЕ требуют DELIMITER и без проблем импортируются
--  в phpMyAdmin любой версии.
--
--  Триггеры создаются ДО загрузки данных, поэтому quota_alerts
--  в 03_seed.sql заполняется автоматически.
-- =====================================================================

USE api_platform;

DROP TRIGGER IF EXISTS trg_quota_usage_ai;
DROP TRIGGER IF EXISTS trg_quota_usage_au;

-- ---------------------------------------------------------------------
-- 1) Появился новый факт расхода квоты
-- ---------------------------------------------------------------------
CREATE TRIGGER trg_quota_usage_ai
AFTER INSERT ON quota_usage
FOR EACH ROW
INSERT IGNORE INTO quota_alerts
    (subscription_id, quota_id, period_start, threshold_pct, usage_value)
SELECT NEW.subscription_id,
       pq.quota_id,
       NEW.period_start,
       CASE WHEN NEW.used_value >= pq.limit_value THEN 100 ELSE 80 END,
       NEW.used_value
FROM plan_quotas pq
WHERE pq.quota_id = NEW.quota_id
  AND pq.limit_value > 0
  AND NEW.used_value >= pq.limit_value * 0.8;

-- ---------------------------------------------------------------------
-- 2) Расход квоты увеличился (обновление агрегата)
-- ---------------------------------------------------------------------
CREATE TRIGGER trg_quota_usage_au
AFTER UPDATE ON quota_usage
FOR EACH ROW
INSERT IGNORE INTO quota_alerts
    (subscription_id, quota_id, period_start, threshold_pct, usage_value)
SELECT NEW.subscription_id,
       pq.quota_id,
       NEW.period_start,
       CASE WHEN NEW.used_value >= pq.limit_value THEN 100 ELSE 80 END,
       NEW.used_value
FROM plan_quotas pq
WHERE pq.quota_id = NEW.quota_id
  AND pq.limit_value > 0
  AND NEW.used_value <> OLD.used_value
  AND NEW.used_value >= pq.limit_value * 0.8;


-- #####################################################################
-- #  3/4  ДЕМОНСТРАЦИОННЫЕ ДАННЫЕ
-- #####################################################################

-- =====================================================================
--  Файл: 03_seed.sql
--  Демонстрационные данные (сгенерированы tools/generate_seed.py)
--  Порядок загрузки: 01_schema.sql -> 02_triggers.sql -> 03_seed.sql
--  Оповещения quota_alerts создаются триггерами автоматически.
-- =====================================================================

USE api_platform;
SET NAMES utf8mb4;

-- Роли (справочник)
INSERT INTO roles (role_id, code, name, description, is_internal) VALUES
  (1, 'platform_admin', 'Администратор платформы', 'Полный доступ, управление пользователями и правами', 1),
  (2, 'vendor_manager', 'Менеджер вендоров', 'Онбординг, аккредитация и жизненный цикл вендоров', 1),
  (3, 'support_engineer', 'Инженер поддержки', 'Диагностика подписок, ключей и лимитов', 1),
  (4, 'billing_analyst', 'Аналитик биллинга', 'Тарифы, квоты и сверхлимитное потребление', 1),
  (5, 'data_analyst', 'Аналитик данных', 'Только чтение отчётности и представлений', 1),
  (6, 'auditor', 'Аудитор', 'Только чтение журналов и истории статусов', 1);
-- строк: 6

-- Статусы жизненного цикла вендора
INSERT INTO vendor_statuses (status_id, code, name, description, is_terminal, sort_order) VALUES
  (1, 'draft', 'Черновик', 'Вендор зарегистрирован, документы не поданы', 0, 10),
  (2, 'review', 'На проверке', 'Аккредитация и проверка API-контрактов', 0, 20),
  (3, 'active', 'Активен', 'API опубликованы, подписки разрешены', 0, 30),
  (4, 'suspended', 'Приостановлен', 'Доступ ограничен до устранения нарушений', 0, 40),
  (5, 'deprecated', 'Выводится из эксплуатации', 'Продукты закрыты для новых подписок', 0, 50),
  (6, 'archived', 'Архив', 'Сотрудничество завершено, данные только для чтения', 1, 60);
-- строк: 6

-- Метрики квот
INSERT INTO metrics (metric_id, code, name, unit) VALUES
  (1, 'requests', 'Количество запросов', 'шт.'),
  (2, 'bandwidth_mb', 'Трафик ответов', 'МБ'),
  (3, 'tokens', 'Обработанные токены', 'шт.'),
  (4, 'storage_gb', 'Хранилище данных', 'ГБ');
-- строк: 4

-- Пользователи платформы (пароль — только хеш)
INSERT INTO users (user_id, email, full_name, password_hash, role_id, is_active, created_at) VALUES
  (1, 'a.kovaleva@apiplatform.io', 'Анна Ковалёва', '$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy', 1, 1, '2024-01-05 09:00:00'),
  (2, 'e.morozov@apiplatform.io', 'Егор Морозов', '$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy', 2, 1, '2024-01-08 09:00:00'),
  (3, 'i.smirnova@apiplatform.io', 'Ирина Смирнова', '$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy', 2, 1, '2024-02-12 09:00:00'),
  (4, 'd.orlov@apiplatform.io', 'Дмитрий Орлов', '$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy', 2, 1, '2024-03-01 09:00:00'),
  (5, 'k.nikolaeva@apiplatform.io', 'Ксения Николаева', '$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy', 3, 1, '2024-03-11 09:00:00'),
  (6, 'p.volkov@apiplatform.io', 'Павел Волков', '$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy', 3, 0, '2024-04-02 09:00:00'),
  (7, 's.lebedev@apiplatform.io', 'Сергей Лебедев', '$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy', 4, 1, '2024-04-15 09:00:00'),
  (8, 'm.zaitseva@apiplatform.io', 'Мария Зайцева', '$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy', 5, 1, '2024-05-06 09:00:00'),
  (9, 'a.frolov@apiplatform.io', 'Артём Фролов', '$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy', 6, 1, '2024-05-20 09:00:00'),
  (10, 't.guseva@apiplatform.io', 'Татьяна Гусева', '$2b$12$Q9m6dJb4Xk1sVn7yT2pQeO8wRc5aZ0uLhG3fN1iK7vB9xM4sD6tWy', 2, 1, '2024-06-03 09:00:00');
-- строк: 10

-- Вендоры
INSERT INTO vendors (vendor_id, code, name, legal_name, country_code, website, contact_email, current_status_id, onboarded_at) VALUES
  (1, 'NWX', 'NordWeather Analytics', 'NordWeather Analytics Oy', 'FI', 'https://nordweather.example', 'partners@nordweather.example', 3, '2024-02-05'),
  (2, 'HMD', 'Helsinki Mobility Data', 'Helsinki Mobility Data Oy', 'FI', 'https://hmobility.example', 'api@hmobility.example', 3, '2024-03-18'),
  (3, 'ARCPAY', 'Arctic Payments', 'Arctic Payments AS', 'EE', 'https://arcticpay.example', 'integrations@arcticpay.example', 3, '2024-05-22'),
  (4, 'SIBLOG', 'Siberia Logistics API', 'Siblog Transport LLC', 'RU', 'https://siblog.example', 'dev@sidblog.example', 4, '2024-07-01'),
  (5, 'MEDSCAN', 'MedScan Imaging', 'MedScan Imaging GmbH', 'DE', 'https://medscan.example', 'dicom@medscan.example', 3, '2024-09-09'),
  (6, 'GRID', 'GreenGrid Energy', 'GreenGrid Energy AB', 'SE', 'https://greengrid.example', 'pilot@greengrid.example', 2, '2026-11-01'),
  (7, 'TALKTEL', 'TalkTel Messaging', 'TalkTel Sp. z o.o.', 'PL', 'https://talktel.example', 'sms@talktel.example', 3, '2024-11-14'),
  (8, 'OLDFEED', 'OldFeed Market Data', 'OldFeed Data B.V.', 'NL', 'https://oldfeed.example', 'sales@oldfeed.example', 5, '2021-04-01'),
  (9, 'LEGMAP', 'Legacy Maps Service', 'Legacy Maps Ltd', 'GB', 'https://legacymaps.example', 'ops@legacymaps.example', 6, '2019-06-20');
-- строк: 9

-- M:N — менеджеры вендоров
INSERT INTO vendor_managers (vendor_id, user_id, appointed_at, is_primary) VALUES
  (1, 2, '2024-02-05', 1),
  (1, 10, '2024-02-05', 0),
  (2, 4, '2024-03-18', 1),
  (3, 2, '2024-05-22', 1),
  (3, 3, '2024-06-01', 0),
  (4, 3, '2024-07-01', 1),
  (5, 4, '2024-09-09', 1),
  (6, 10, '2026-11-01', 1),
  (7, 2, '2024-11-14', 1),
  (8, 3, '2021-04-01', 1),
  (9, 4, '2019-06-20', 1),
  (3, 10, '2025-02-10', 0),
  (1, 4, '2025-09-01', 0);
-- строк: 13

-- История жизненного цикла вендоров
INSERT INTO vendor_status_history (history_id, vendor_id, from_status_id, to_status_id, changed_by, changed_at, reason) VALUES
  (1, 1, NULL, 1, 2, '2024-01-15 10:15:00', 'Регистрация вендора'),
  (2, 1, 1, 2, 10, '2024-01-22 11:40:00', 'Документы поданы на аккредитацию'),
  (3, 1, 2, 3, 2, '2024-02-05 14:05:00', 'Аккредитация пройдена'),
  (4, 2, NULL, 1, 4, '2024-02-20 09:30:00', 'Регистрация вендора'),
  (5, 2, 1, 2, 10, '2024-03-01 10:00:00', 'Документы поданы на аккредитацию'),
  (6, 2, 2, 3, 4, '2024-03-18 16:20:00', 'Аккредитация пройдена'),
  (7, 3, NULL, 1, 3, '2024-04-10 12:00:00', 'Регистрация вендора'),
  (8, 3, 1, 2, 3, '2024-05-02 09:15:00', 'Документы поданы на аккредитацию'),
  (9, 3, 2, 3, 2, '2024-05-22 15:45:00', 'Аккредитация пройдена'),
  (10, 4, NULL, 1, 3, '2024-06-05 11:10:00', 'Регистрация вендора'),
  (11, 4, 1, 2, 3, '2024-06-20 10:25:00', 'Документы поданы на аккредитацию'),
  (12, 4, 2, 3, 3, '2024-07-01 13:00:00', 'Аккредитация пройдена'),
  (13, 4, 3, 4, 3, '2026-09-12 17:30:00', 'Нарушение SLA: доступность ниже 97 %'),
  (14, 5, NULL, 1, 4, '2024-08-01 09:00:00', 'Регистрация вендора'),
  (15, 5, 1, 2, 4, '2024-08-25 12:15:00', 'Документы поданы на аккредитацию'),
  (16, 5, 2, 3, 4, '2024-09-09 10:50:00', 'Аккредитация пройдена'),
  (17, 6, NULL, 1, 10, '2026-11-01 09:00:00', 'Пилотный онбординг'),
  (18, 6, 1, 2, 10, '2026-11-20 14:00:00', 'Заявка на аккредитацию'),
  (19, 7, NULL, 1, 3, '2024-10-20 10:00:00', 'Регистрация вендора'),
  (20, 7, 1, 2, 3, '2024-11-01 09:40:00', 'Документы поданы на аккредитацию'),
  (21, 7, 2, 3, 2, '2024-11-14 11:20:00', 'Аккредитация пройдена'),
  (22, 8, NULL, 1, 3, '2021-03-01 09:00:00', 'Регистрация вендора'),
  (23, 8, 1, 2, 3, '2021-03-15 10:30:00', 'Документы поданы на аккредитацию'),
  (24, 8, 2, 3, 3, '2021-04-01 12:00:00', 'Аккредитация пройдена'),
  (25, 8, 3, 5, 3, '2026-06-15 16:00:00', 'Продукт выводится из эксплуатации'),
  (26, 9, NULL, 1, 4, '2019-05-20 09:00:00', 'Регистрация вендора'),
  (27, 9, 1, 2, 4, '2019-06-01 10:10:00', 'Документы поданы на аккредитацию'),
  (28, 9, 2, 3, 4, '2019-06-20 11:30:00', 'Аккредитация пройдена'),
  (29, 9, 3, 5, 4, '2026-01-10 15:00:00', 'Прекращение поддержки продукта'),
  (30, 9, 5, 6, 4, '2026-03-01 09:15:00', 'Контракт закрыт, вендор в архиве');
-- строк: 30

-- Аккредитации вендоров
INSERT INTO vendor_reviews (review_id, vendor_id, reviewer_id, decision, comments, reviewed_at) VALUES
  (1, 1, 2, 'approved', 'Аккредитация пройдена, SLA подтверждён', '2024-02-05 13:50:00'),
  (2, 2, 4, 'approved', 'Документы и контракты в порядке', '2024-03-18 16:10:00'),
  (3, 3, 2, 'approved', 'PCI DSS подтверждён', '2024-05-22 15:30:00'),
  (4, 4, 3, 'changes_requested', 'Требуется обновить SLA и контакты', '2024-06-25 10:00:00'),
  (5, 4, 3, 'approved', 'Замечания устранены', '2024-07-01 12:50:00'),
  (6, 5, 4, 'approved', 'Медицинские данные: подтверждена обработка', '2024-09-09 10:40:00'),
  (7, 6, 10, 'changes_requested', 'Не хватает описания тарифов и квот', '2026-11-22 11:00:00'),
  (8, 7, 2, 'approved', 'Аккредитация пройдена', '2024-11-14 11:10:00'),
  (9, 8, 3, 'approved', 'Аккредитация пройдена', '2021-04-01 11:50:00'),
  (10, 8, 3, 'approved', 'Перевод в deprecated согласован', '2026-06-15 15:50:00'),
  (11, 9, 4, 'approved', 'Аккредитация пройдена', '2019-06-20 11:20:00'),
  (12, 9, 4, 'approved', 'Архивирование согласовано', '2026-03-01 09:00:00');
-- строк: 12

-- API-продукты
INSERT INTO api_products (product_id, vendor_id, code, name, version, category, description, is_public, published_at, retired_at) VALUES
  (1, 1, 'NWX-FORECAST', 'Weather Forecast API', 'v2', 'weather', 'Прогноз погоды по координатам на 10 суток', 1, '2024-02-10 12:00:00', NULL),
  (2, 1, 'NWX-ALERTS', 'Weather Alerts API', 'v1', 'weather', 'Штормовые предупреждения и уведомления', 1, '2024-04-02 12:00:00', NULL),
  (3, 1, 'NWX-CLIMATE', 'Historical Climate API', 'v1', 'climate', 'Климатические нормы и тренды с 1990 года', 1, '2024-06-15 12:00:00', NULL),
  (4, 2, 'HMD-TRANSIT', 'Transit Realtime API', 'v1', 'mobility', 'Позиции транспорта и остановки в реальном времени', 1, '2024-03-25 12:00:00', NULL),
  (5, 2, 'HMD-JOURNEY', 'Journey Planner API', 'v2', 'mobility', 'Построение маршрутов с пересадками', 1, '2024-05-06 12:00:00', NULL),
  (6, 3, 'ARCPAY-PAYINIT', 'Payments Initiation API', 'v3', 'payments', 'Инициирование платежей PSD2', 1, '2024-05-30 12:00:00', NULL),
  (7, 3, 'ARCPAY-ACCTINFO', 'Account Information API', 'v2', 'payments', 'Данные счетов с согласия клиента', 1, '2024-06-10 12:00:00', NULL),
  (8, 3, 'ARCPAY-FXRATES', 'FX Rates API', 'v1', 'finance', 'Курсы валют и история изменений', 1, '2024-07-01 12:00:00', NULL),
  (9, 4, 'SIBLOG-SHIP', 'Shipment Tracking API', 'v1', 'logistics', 'Трекинг отправлений по всей Сибири', 1, '2024-07-15 12:00:00', NULL),
  (10, 4, 'SIBLOG-SLOTS', 'Warehouse Slots API', 'v1', 'logistics', 'Бронирование слотов на складах', 1, '2024-08-01 12:00:00', NULL),
  (11, 5, 'MEDSCAN-DICOM', 'DICOM Gateway API', 'v1', 'healthcare', 'Передача исследований DICOM', 1, '2024-09-20 12:00:00', NULL),
  (12, 6, 'GRID-USAGE', 'Grid Consumption API', 'v1', 'energy', 'Потребление и прогноз по умным счётчикам', 0, NULL, NULL),
  (13, 7, 'TALKTEL-SMS', 'SMS Gateway API', 'v1', 'messaging', 'Отправка SMS и статусы доставки', 1, '2024-11-20 12:00:00', NULL),
  (14, 8, 'OLDFEED-QUOTES', 'Market Quotes API', 'v1', 'market-data', 'Котировки акций в реальном времени', 0, '2021-04-10 12:00:00', NULL);
-- строк: 14

-- Эндпоинты
INSERT INTO api_endpoints (endpoint_id, product_id, http_method, path, summary, is_deprecated) VALUES
  (1, 1, 'GET', '/v2/forecast', 'Прогноз на 10 суток', 0),
  (2, 1, 'GET', '/v2/forecast/hourly', 'Почасовой прогноз', 0),
  (3, 1, 'GET', '/v2/locations/{locationId}', 'Прогноз по локации', 0),
  (4, 1, 'GET', '/v2/locations', 'Поиск локации', 0),
  (5, 2, 'GET', '/v1/alerts', 'Активные предупреждения', 0),
  (6, 2, 'GET', '/v1/alerts/{alertId}', 'Детали предупреждения', 0),
  (7, 2, 'POST', '/v1/alerts/subscriptions', 'Подписка на уведомления', 0),
  (8, 3, 'GET', '/v1/climate/normals', 'Климатические нормы', 0),
  (9, 3, 'GET', '/v1/climate/trends', 'Тренды по станциям', 0),
  (10, 4, 'GET', '/v1/vehicles', 'Все транспортные средства', 0),
  (11, 4, 'GET', '/v1/vehicles/{vehicleId}', 'Позиция транспортного средства', 0),
  (12, 4, 'GET', '/v1/routes/{routeId}/stops', 'Остановки маршрута', 0),
  (13, 5, 'POST', '/v2/journey/plan', 'Построить маршрут', 0),
  (14, 5, 'GET', '/v2/journey/{journeyId}', 'Детали маршрута', 0),
  (15, 5, 'GET', '/v2/disruptions', 'Сбои в движении', 0),
  (16, 6, 'POST', '/v3/payments', 'Создать платёж', 0),
  (17, 6, 'GET', '/v3/payments/{paymentId}', 'Статус платежа', 0),
  (18, 6, 'POST', '/v3/payments/{paymentId}/refund', 'Возврат платежа', 0),
  (19, 6, 'GET', '/v3/payments', 'Список платежей', 0),
  (20, 7, 'GET', '/v2/accounts', 'Список счетов', 0),
  (21, 7, 'GET', '/v2/accounts/{accountId}', 'Баланс и реквизиты', 0),
  (22, 7, 'GET', '/v2/accounts/{accountId}/transactions', 'Операции по счёту', 0),
  (23, 8, 'GET', '/v1/rates', 'Текущие курсы', 0),
  (24, 8, 'GET', '/v1/rates/{base}/{quote}', 'Курс пары валют', 0),
  (25, 8, 'GET', '/v1/rates/history', 'История курсов', 0),
  (26, 9, 'GET', '/v1/shipments/{trackingNumber}', 'Трекинг отправления', 0),
  (27, 9, 'POST', '/v1/shipments', 'Создать отправление', 0),
  (28, 9, 'GET', '/v1/shipments', 'Список отправлений', 0),
  (29, 10, 'GET', '/v1/warehouses/{warehouseId}/slots', 'Свободные слоты', 0),
  (30, 10, 'POST', '/v1/bookings', 'Забронировать слот', 0),
  (31, 10, 'DELETE', '/v1/bookings/{bookingId}', 'Отменить бронь', 0),
  (32, 11, 'GET', '/v1/studies/{studyId}', 'Метаданные исследования', 0),
  (33, 11, 'GET', '/v1/studies/{studyId}/instances', 'Список снимков', 0),
  (34, 11, 'POST', '/v1/studies', 'Загрузить исследование', 0),
  (35, 12, 'GET', '/v1/metering/consumption', 'Потребление по счётчику', 0),
  (36, 12, 'GET', '/v1/metering/price', 'Тариф на энергию', 0),
  (37, 12, 'GET', '/v1/metering/forecast', 'Прогноз потребления', 0),
  (38, 13, 'POST', '/v1/messages', 'Отправить SMS', 0),
  (39, 13, 'GET', '/v1/messages/{messageId}', 'Статус доставки', 0),
  (40, 13, 'POST', '/v1/senders', 'Регистрация отправителя', 0),
  (41, 14, 'GET', '/v1/quotes/{symbol}', 'Котировка инструмента', 0),
  (42, 14, 'GET', '/v1/quotes', 'Пакет котировок', 0),
  (43, 14, 'GET', '/v1/quotes/history', 'История котировок', 0);
-- строк: 43

-- Тарифные планы
INSERT INTO plans (plan_id, product_id, code, name, monthly_price, currency, rate_limit_per_sec, is_active) VALUES
  (1, 1, 'nwx-forecast-free', 'Free', 0, 'EUR', 5, 1),
  (2, 1, 'nwx-forecast-business', 'Business', 149, 'EUR', 50, 1),
  (3, 2, 'nwx-alerts-free', 'Free', 0, 'EUR', 5, 1),
  (4, 2, 'nwx-alerts-business', 'Business', 99, 'EUR', 50, 1),
  (5, 3, 'nwx-climate-free', 'Free', 0, 'EUR', 5, 1),
  (6, 3, 'nwx-climate-business', 'Business', 129, 'EUR', 50, 1),
  (7, 4, 'hmd-transit-free', 'Free', 0, 'EUR', 5, 1),
  (8, 4, 'hmd-transit-business', 'Business', 179, 'EUR', 50, 1),
  (9, 5, 'hmd-journey-free', 'Free', 0, 'EUR', 5, 1),
  (10, 5, 'hmd-journey-business', 'Business', 219, 'EUR', 50, 1),
  (11, 6, 'arcpay-payinit-free', 'Free', 0, 'EUR', 5, 1),
  (12, 6, 'arcpay-payinit-business', 'Business', 299, 'EUR', 50, 1),
  (13, 7, 'arcpay-acctinfo-free', 'Free', 0, 'EUR', 5, 1),
  (14, 7, 'arcpay-acctinfo-business', 'Business', 249, 'EUR', 50, 1),
  (15, 8, 'arcpay-fxrates-free', 'Free', 0, 'EUR', 5, 1),
  (16, 8, 'arcpay-fxrates-business', 'Business', 99, 'EUR', 50, 1),
  (17, 9, 'siblog-ship-free', 'Free', 0, 'EUR', 5, 1),
  (18, 9, 'siblog-ship-business', 'Business', 189, 'EUR', 50, 1),
  (19, 10, 'siblog-slots-free', 'Free', 0, 'EUR', 5, 1),
  (20, 10, 'siblog-slots-business', 'Business', 129, 'EUR', 50, 1),
  (21, 11, 'medscan-dicom-free', 'Free', 0, 'EUR', 5, 1),
  (22, 11, 'medscan-dicom-business', 'Business', 349, 'EUR', 50, 1),
  (23, 12, 'grid-usage-free', 'Free', 0, 'EUR', 5, 1),
  (24, 12, 'grid-usage-business', 'Business', 199, 'EUR', 50, 1),
  (25, 13, 'talktel-sms-free', 'Free', 0, 'EUR', 5, 1),
  (26, 13, 'talktel-sms-business', 'Business', 59, 'EUR', 50, 1),
  (27, 14, 'oldfeed-quotes-free', 'Free', 0, 'EUR', 5, 1),
  (28, 14, 'oldfeed-quotes-business', 'Business', 89, 'EUR', 50, 0);
-- строк: 28

-- Квоты тарифных планов
INSERT INTO plan_quotas (quota_id, plan_id, metric_id, quota_period, limit_value, overage_price) VALUES
  (1, 1, 1, 'month', 10000, NULL),
  (2, 1, 2, 'month', 5000, NULL),
  (3, 2, 1, 'month', 500000, 1e-05),
  (4, 2, 2, 'month', 250000, 0.0002),
  (5, 3, 1, 'month', 10000, NULL),
  (6, 3, 2, 'month', 5000, NULL),
  (7, 4, 1, 'month', 500000, 1e-05),
  (8, 4, 2, 'month', 250000, 0.0002),
  (9, 5, 1, 'month', 10000, NULL),
  (10, 5, 2, 'month', 5000, NULL),
  (11, 6, 1, 'month', 500000, 1e-05),
  (12, 6, 2, 'month', 250000, 0.0002),
  (13, 7, 1, 'month', 10000, NULL),
  (14, 7, 2, 'month', 5000, NULL),
  (15, 8, 1, 'month', 500000, 1e-05),
  (16, 8, 2, 'month', 250000, 0.0002),
  (17, 9, 1, 'month', 10000, NULL),
  (18, 9, 2, 'month', 5000, NULL),
  (19, 10, 1, 'month', 500000, 1e-05),
  (20, 10, 2, 'month', 250000, 0.0002),
  (21, 11, 1, 'month', 10000, NULL),
  (22, 11, 2, 'month', 10000, NULL),
  (23, 12, 1, 'month', 500000, 1e-05),
  (24, 12, 2, 'month', 500000, 0.0002),
  (25, 13, 1, 'month', 10000, NULL),
  (26, 13, 2, 'month', 10000, NULL),
  (27, 14, 1, 'month', 500000, 1e-05),
  (28, 14, 2, 'month', 500000, 0.0002),
  (29, 15, 1, 'month', 10000, NULL),
  (30, 15, 2, 'month', 5000, NULL),
  (31, 16, 1, 'month', 500000, 1e-05),
  (32, 16, 2, 'month', 250000, 0.0002),
  (33, 17, 1, 'month', 10000, NULL),
  (34, 17, 2, 'month', 5000, NULL),
  (35, 18, 1, 'month', 500000, 1e-05),
  (36, 18, 2, 'month', 250000, 0.0002),
  (37, 19, 1, 'month', 10000, NULL),
  (38, 19, 2, 'month', 5000, NULL),
  (39, 20, 1, 'month', 500000, 1e-05),
  (40, 20, 2, 'month', 250000, 0.0002),
  (41, 21, 1, 'month', 10000, NULL),
  (42, 21, 2, 'month', 20000, NULL),
  (43, 22, 1, 'month', 500000, 1e-05),
  (44, 22, 2, 'month', 1000000, 0.0002),
  (45, 23, 1, 'month', 10000, NULL),
  (46, 23, 2, 'month', 5000, NULL),
  (47, 24, 1, 'month', 500000, 1e-05),
  (48, 24, 2, 'month', 250000, 0.0002),
  (49, 25, 1, 'month', 10000, NULL),
  (50, 25, 2, 'month', 5000, NULL),
  (51, 26, 1, 'month', 500000, 1e-05),
  (52, 26, 2, 'month', 250000, 0.0002),
  (53, 27, 1, 'month', 10000, NULL),
  (54, 27, 2, 'month', 5000, NULL),
  (55, 28, 1, 'month', 500000, 1e-05),
  (56, 28, 2, 'month', 250000, 0.0002);
-- строк: 56

-- Приложения-потребители
INSERT INTO consumer_apps (app_id, name, owner_email, company, status, created_at) VALUES
  (1, 'Aurora Dashboard', 'ops@nordic-insights.example', 'Nordic Insights Oy', 'active', '2025-01-15 10:00:00'),
  (2, 'RouteWise', 'dev@routewise.example', 'RouteWise Ltd', 'active', '2025-10-20 11:30:00'),
  (3, 'PayLink Checkout', 'team@paylink.example', 'PayLink AB', 'active', '2025-08-05 09:15:00'),
  (4, 'ColdChain Monitor', 'support@frigo.example', 'Frigo Systems', 'active', '2025-07-11 14:00:00'),
  (5, 'Radiology Portal', 'it@medview.example', 'MedView GmbH', 'active', '2025-04-25 10:45:00'),
  (6, 'HomeEnergy App', 'hello@greenhome.example', 'GreenHome Ltd', 'active', '2026-10-30 12:00:00'),
  (7, 'SmsNotify', 'billing@notifyme.example', 'NotifyMe Sp. z o.o.', 'suspended', '2025-03-14 16:20:00'),
  (8, 'QuantDesk', 'api@quantdesk.example', 'QuantDesk BV', 'active', '2024-01-20 08:50:00'),
  (9, 'TravelMate', 'dev@travelmate.example', 'TravelMate Oy', 'active', '2026-01-25 13:10:00'),
  (10, 'FleetOps', 'ops@fleetops.example', 'FleetOps AS', 'active', '2026-02-18 09:40:00'),
  (11, 'CityPulse', 'data@citypulse.example', 'Helsinki City', 'active', '2026-11-20 15:30:00'),
  (12, 'DataHarvest', 'kontakt@dataharvest.example', 'DataHarvest GmbH', 'closed', '2023-08-15 10:00:00');
-- строк: 12

-- Подписки (M:N: приложения <-> планы)
INSERT INTO subscriptions (subscription_id, app_id, plan_id, status, starts_on, ends_on, created_at) VALUES
  (1, 1, 1, 'active', '2025-03-01', NULL, '2025-03-01 09:00:00'),
  (2, 1, 2, 'active', '2025-06-15', NULL, '2025-06-15 09:00:00'),
  (3, 2, 10, 'active', '2026-01-10', NULL, '2026-01-10 09:00:00'),
  (4, 2, 7, 'active', '2025-11-05', NULL, '2025-11-05 09:00:00'),
  (5, 3, 12, 'active', '2025-09-01', NULL, '2025-09-01 09:00:00'),
  (6, 3, 14, 'active', '2025-09-01', NULL, '2025-09-01 09:00:00'),
  (7, 3, 15, 'active', '2026-04-01', NULL, '2026-04-01 09:00:00'),
  (8, 4, 18, 'suspended', '2025-08-10', NULL, '2025-08-10 09:00:00'),
  (9, 4, 19, 'cancelled', '2025-08-10', '2026-05-31', '2025-08-10 09:00:00'),
  (10, 5, 22, 'active', '2025-05-12', NULL, '2025-05-12 09:00:00'),
  (11, 6, 23, 'trial', '2026-11-25', '2026-12-25', '2026-11-25 09:00:00'),
  (12, 7, 25, 'suspended', '2025-04-01', NULL, '2025-04-01 09:00:00'),
  (13, 8, 27, 'expired', '2024-02-01', '2026-06-30', '2024-02-01 09:00:00'),
  (14, 9, 3, 'active', '2026-02-01', NULL, '2026-02-01 09:00:00'),
  (15, 9, 7, 'active', '2026-02-01', NULL, '2026-02-01 09:00:00'),
  (16, 10, 19, 'trial', '2026-12-05', '2027-01-05', '2026-12-05 09:00:00'),
  (17, 11, 9, 'active', '2026-03-01', NULL, '2026-03-01 09:00:00'),
  (18, 11, 1, 'active', '2026-03-01', NULL, '2026-03-01 09:00:00'),
  (19, 3, 6, 'active', '2026-05-20', NULL, '2026-05-20 09:00:00'),
  (20, 12, 28, 'expired', '2023-09-01', '2025-12-31', '2023-09-01 09:00:00'),
  (21, 2, 5, 'active', '2026-06-01', NULL, '2026-06-01 09:00:00'),
  (22, 1, 7, 'trial', '2026-12-10', '2027-01-10', '2026-12-10 09:00:00'),
  (23, 8, 16, 'active', '2026-07-01', NULL, '2026-07-01 09:00:00'),
  (24, 10, 8, 'active', '2026-07-15', NULL, '2026-07-15 09:00:00'),
  (25, 6, 22, 'active', '2026-08-01', NULL, '2026-08-01 09:00:00'),
  (26, 9, 5, 'active', '2026-09-01', NULL, '2026-09-01 09:00:00');
-- строк: 26

-- API-ключи
INSERT INTO api_keys (key_id, subscription_id, key_prefix, key_hash, label, is_active, expires_at, last_used_at, created_at, revoked_at) VALUES
  (1, 1, 'ak_live_0001', '1000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 21:58:00', '2025-03-01 10:30:00', NULL),
  (2, 2, 'ak_live_0002', '2000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 21:51:00', '2025-06-15 10:30:00', NULL),
  (3, 2, 'ak_live_0003', '3000000000000000000000000000000000000000000000000000000000000000', 'Ключ резервный', 0, NULL, NULL, '2025-06-15 10:30:00', '2025-10-13 10:30:00'),
  (4, 3, 'ak_live_0004', '4000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 21:37:00', '2026-01-10 10:30:00', NULL),
  (5, 4, 'ak_live_0005', '5000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 21:30:00', '2025-11-05 10:30:00', NULL),
  (6, 5, 'ak_live_0006', '6000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 21:23:00', '2025-09-01 10:30:00', NULL),
  (7, 5, 'ak_live_0007', '7000000000000000000000000000000000000000000000000000000000000000', 'Ключ резервный', 0, NULL, NULL, '2025-09-01 10:30:00', '2025-12-30 10:30:00'),
  (8, 6, 'ak_live_0008', '8000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 21:09:00', '2025-09-01 10:30:00', NULL),
  (9, 7, 'ak_live_0009', '9000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 21:02:00', '2026-04-01 10:30:00', NULL),
  (10, 8, 'ak_live_0010', 'a000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 20:55:00', '2025-08-10 10:30:00', NULL),
  (11, 10, 'ak_live_0011', 'b000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 20:48:00', '2025-05-12 10:30:00', NULL),
  (12, 10, 'ak_live_0012', 'c000000000000000000000000000000000000000000000000000000000000000', 'Ключ резервный', 0, NULL, NULL, '2025-05-12 10:30:00', '2025-09-09 10:30:00'),
  (13, 11, 'ak_test_0013', 'd000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 20:34:00', '2026-11-25 10:30:00', NULL),
  (14, 12, 'ak_live_0014', 'e000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 20:27:00', '2025-04-01 10:30:00', NULL),
  (15, 14, 'ak_live_0015', 'f000000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 20:20:00', '2026-02-01 10:30:00', NULL),
  (16, 15, 'ak_live_0016', '0100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 20:13:00', '2026-02-01 10:30:00', NULL),
  (17, 16, 'ak_test_0017', '1100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 20:06:00', '2026-12-05 10:30:00', NULL),
  (18, 17, 'ak_live_0018', '2100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 19:59:00', '2026-03-01 10:30:00', NULL),
  (19, 18, 'ak_live_0019', '3100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 19:52:00', '2026-03-01 10:30:00', NULL),
  (20, 19, 'ak_live_0020', '4100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 19:45:00', '2026-05-20 10:30:00', NULL),
  (21, 19, 'ak_live_0021', '5100000000000000000000000000000000000000000000000000000000000000', 'Ключ резервный', 0, NULL, NULL, '2026-05-20 10:30:00', '2026-09-17 10:30:00'),
  (22, 21, 'ak_live_0022', '6100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 19:31:00', '2026-06-01 10:30:00', NULL),
  (23, 22, 'ak_test_0023', '7100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 19:24:00', '2026-12-10 10:30:00', NULL),
  (24, 23, 'ak_live_0024', '8100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 19:17:00', '2026-07-01 10:30:00', NULL),
  (25, 23, 'ak_live_0025', '9100000000000000000000000000000000000000000000000000000000000000', 'Ключ резервный', 0, NULL, NULL, '2026-07-01 10:30:00', '2026-10-29 10:30:00'),
  (26, 24, 'ak_live_0026', 'a100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 19:03:00', '2026-07-15 10:30:00', NULL),
  (27, 25, 'ak_live_0027', 'b100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 18:56:00', '2026-08-01 10:30:00', NULL),
  (28, 26, 'ak_live_0028', 'c100000000000000000000000000000000000000000000000000000000000000', 'Ключ основной', 1, '2027-12-31 23:59:00', '2026-12-15 18:49:00', '2026-09-01 10:30:00', NULL);
-- строк: 28

-- Расход квот (триггеры создадут quota_alerts)
INSERT INTO quota_usage (usage_id, subscription_id, quota_id, period_start, used_value, updated_at) VALUES
  (1, 1, 1, '2026-10-01', 8300, '2026-10-16 03:30:00'),
  (2, 1, 2, '2026-10-01', 5350, '2026-10-16 03:30:00'),
  (3, 1, 1, '2026-11-01', 10700, '2026-11-16 03:30:00'),
  (4, 1, 2, '2026-11-01', 4800, '2026-11-16 03:30:00'),
  (5, 1, 1, '2026-12-01', 9600, '2026-12-15 03:30:00'),
  (6, 1, 2, '2026-12-01', 6200, '2026-12-15 03:30:00'),
  (7, 2, 3, '2026-10-01', 620000, '2026-10-16 03:30:00'),
  (8, 2, 4, '2026-10-01', 177500, '2026-10-16 03:30:00'),
  (9, 2, 3, '2026-11-01', 355000, '2026-11-16 03:30:00'),
  (10, 2, 4, '2026-11-01', 112500, '2026-11-16 03:30:00'),
  (11, 2, 3, '2026-12-01', 225000, '2026-12-15 03:30:00'),
  (12, 2, 4, '2026-12-01', 220000, '2026-12-15 03:30:00'),
  (13, 3, 19, '2026-10-01', 415000, '2026-10-16 03:30:00'),
  (14, 3, 20, '2026-10-01', 267500, '2026-10-16 03:30:00'),
  (15, 3, 19, '2026-11-01', 535000, '2026-11-16 03:30:00'),
  (16, 3, 20, '2026-11-01', 240000, '2026-11-16 03:30:00'),
  (17, 3, 19, '2026-12-01', 480000, '2026-12-15 03:30:00'),
  (18, 3, 20, '2026-12-01', 310000, '2026-12-15 03:30:00'),
  (19, 4, 13, '2026-10-01', 4500, '2026-10-16 03:30:00'),
  (20, 4, 14, '2026-10-01', 4400, '2026-10-16 03:30:00'),
  (21, 4, 13, '2026-11-01', 8800, '2026-11-16 03:30:00'),
  (22, 4, 14, '2026-11-01', 5100, '2026-11-16 03:30:00'),
  (23, 4, 13, '2026-12-01', 10200, '2026-12-15 03:30:00'),
  (24, 4, 14, '2026-12-01', 1700, '2026-12-15 03:30:00'),
  (25, 5, 23, '2026-10-01', 440000, '2026-10-16 03:30:00'),
  (26, 5, 24, '2026-10-01', 510000, '2026-10-16 03:30:00'),
  (27, 5, 23, '2026-11-01', 510000, '2026-11-16 03:30:00'),
  (28, 5, 24, '2026-11-01', 170000, '2026-11-16 03:30:00'),
  (29, 5, 23, '2026-12-01', 170000, '2026-12-15 03:30:00'),
  (30, 5, 24, '2026-12-01', 290000, '2026-12-15 03:30:00'),
  (31, 6, 27, '2026-10-01', 535000, '2026-10-16 03:30:00'),
  (32, 6, 28, '2026-10-01', 480000, '2026-10-16 03:30:00'),
  (33, 6, 27, '2026-11-01', 480000, '2026-11-16 03:30:00'),
  (34, 6, 28, '2026-11-01', 620000, '2026-11-16 03:30:00'),
  (35, 6, 27, '2026-12-01', 620000, '2026-12-15 03:30:00'),
  (36, 6, 28, '2026-12-01', 355000, '2026-12-15 03:30:00'),
  (37, 7, 29, '2026-10-01', 7100, '2026-10-16 03:30:00'),
  (38, 7, 30, '2026-10-01', 2250, '2026-10-16 03:30:00'),
  (39, 7, 29, '2026-11-01', 4500, '2026-11-16 03:30:00'),
  (40, 7, 30, '2026-11-01', 4400, '2026-11-16 03:30:00'),
  (41, 7, 29, '2026-12-01', 8800, '2026-12-15 03:30:00'),
  (42, 7, 30, '2026-12-01', 5100, '2026-12-15 03:30:00'),
  (43, 8, 35, '2026-10-01', 450000, '2026-10-16 03:30:00'),
  (44, 8, 36, '2026-10-01', 275000, '2026-10-16 03:30:00'),
  (45, 8, 35, '2026-11-01', 450000, '2026-11-16 03:30:00'),
  (46, 8, 36, '2026-11-01', 275000, '2026-11-16 03:30:00'),
  (47, 8, 35, '2026-12-01', 450000, '2026-12-15 03:30:00'),
  (48, 8, 36, '2026-12-01', 275000, '2026-12-15 03:30:00'),
  (49, 10, 43, '2026-10-01', 535000, '2026-10-16 03:30:00'),
  (50, 10, 44, '2026-10-01', 960000, '2026-10-16 03:30:00'),
  (51, 10, 43, '2026-11-01', 480000, '2026-11-16 03:30:00'),
  (52, 10, 44, '2026-11-01', 1240000, '2026-11-16 03:30:00'),
  (53, 10, 43, '2026-12-01', 620000, '2026-12-15 03:30:00'),
  (54, 10, 44, '2026-12-01', 710000, '2026-12-15 03:30:00'),
  (55, 11, 45, '2026-12-01', 8800, '2026-12-15 03:30:00'),
  (56, 11, 46, '2026-12-01', 5100, '2026-12-15 03:30:00'),
  (57, 12, 49, '2026-10-01', 5800, '2026-10-16 03:30:00'),
  (58, 12, 50, '2026-10-01', 5500, '2026-10-16 03:30:00'),
  (59, 12, 49, '2026-11-01', 8300, '2026-11-16 03:30:00'),
  (60, 12, 50, '2026-11-01', 5500, '2026-11-16 03:30:00'),
  (61, 12, 49, '2026-12-01', 9000, '2026-12-15 03:30:00'),
  (62, 12, 50, '2026-12-01', 5500, '2026-12-15 03:30:00'),
  (63, 14, 5, '2026-10-01', 10200, '2026-10-16 03:30:00'),
  (64, 14, 6, '2026-10-01', 1700, '2026-10-16 03:30:00'),
  (65, 14, 5, '2026-11-01', 3400, '2026-11-16 03:30:00'),
  (66, 14, 6, '2026-11-01', 2900, '2026-11-16 03:30:00'),
  (67, 14, 5, '2026-12-01', 5800, '2026-12-15 03:30:00'),
  (68, 14, 6, '2026-12-01', 4150, '2026-12-15 03:30:00'),
  (69, 15, 13, '2026-10-01', 8800, '2026-10-16 03:30:00'),
  (70, 15, 14, '2026-10-01', 5100, '2026-10-16 03:30:00'),
  (71, 15, 13, '2026-11-01', 10200, '2026-11-16 03:30:00'),
  (72, 15, 14, '2026-11-01', 1700, '2026-11-16 03:30:00'),
  (73, 15, 13, '2026-12-01', 3400, '2026-12-15 03:30:00'),
  (74, 15, 14, '2026-12-01', 2900, '2026-12-15 03:30:00'),
  (75, 16, 37, '2026-12-01', 12400, '2026-12-15 03:30:00'),
  (76, 16, 38, '2026-12-01', 3550, '2026-12-15 03:30:00'),
  (77, 17, 17, '2026-10-01', 9600, '2026-10-16 03:30:00'),
  (78, 17, 18, '2026-10-01', 6200, '2026-10-16 03:30:00'),
  (79, 17, 17, '2026-11-01', 12400, '2026-11-16 03:30:00'),
  (80, 17, 18, '2026-11-01', 3550, '2026-11-16 03:30:00'),
  (81, 17, 17, '2026-12-01', 7100, '2026-12-15 03:30:00'),
  (82, 17, 18, '2026-12-01', 2250, '2026-12-15 03:30:00'),
  (83, 18, 1, '2026-10-01', 10200, '2026-10-16 03:30:00'),
  (84, 18, 2, '2026-10-01', 1700, '2026-10-16 03:30:00'),
  (85, 18, 1, '2026-11-01', 3400, '2026-11-16 03:30:00'),
  (86, 18, 2, '2026-11-01', 2900, '2026-11-16 03:30:00'),
  (87, 18, 1, '2026-12-01', 5800, '2026-12-15 03:30:00'),
  (88, 18, 2, '2026-12-01', 4150, '2026-12-15 03:30:00'),
  (89, 19, 11, '2026-10-01', 170000, '2026-10-16 03:30:00'),
  (90, 19, 12, '2026-10-01', 145000, '2026-10-16 03:30:00'),
  (91, 19, 11, '2026-11-01', 290000, '2026-11-16 03:30:00'),
  (92, 19, 12, '2026-11-01', 207500, '2026-11-16 03:30:00'),
  (93, 19, 11, '2026-12-01', 415000, '2026-12-15 03:30:00'),
  (94, 19, 12, '2026-12-01', 267500, '2026-12-15 03:30:00'),
  (95, 21, 9, '2026-10-01', 3400, '2026-10-16 03:30:00'),
  (96, 21, 10, '2026-10-01', 2900, '2026-10-16 03:30:00'),
  (97, 21, 9, '2026-11-01', 5800, '2026-11-16 03:30:00'),
  (98, 21, 10, '2026-11-01', 4150, '2026-11-16 03:30:00'),
  (99, 21, 9, '2026-12-01', 8300, '2026-12-15 03:30:00'),
  (100, 21, 10, '2026-12-01', 5350, '2026-12-15 03:30:00'),
  (101, 22, 13, '2026-12-01', 4500, '2026-12-15 03:30:00'),
  (102, 22, 14, '2026-12-01', 4400, '2026-12-15 03:30:00'),
  (103, 23, 31, '2026-10-01', 480000, '2026-10-16 03:30:00'),
  (104, 23, 32, '2026-10-01', 310000, '2026-10-16 03:30:00'),
  (105, 23, 31, '2026-11-01', 620000, '2026-11-16 03:30:00'),
  (106, 23, 32, '2026-11-01', 177500, '2026-11-16 03:30:00'),
  (107, 23, 31, '2026-12-01', 355000, '2026-12-15 03:30:00'),
  (108, 23, 32, '2026-12-01', 112500, '2026-12-15 03:30:00'),
  (109, 24, 15, '2026-10-01', 510000, '2026-10-16 03:30:00'),
  (110, 24, 16, '2026-10-01', 85000, '2026-10-16 03:30:00'),
  (111, 24, 15, '2026-11-01', 170000, '2026-11-16 03:30:00'),
  (112, 24, 16, '2026-11-01', 145000, '2026-11-16 03:30:00'),
  (113, 24, 15, '2026-12-01', 290000, '2026-12-15 03:30:00'),
  (114, 24, 16, '2026-12-01', 207500, '2026-12-15 03:30:00'),
  (115, 25, 43, '2026-10-01', 440000, '2026-10-16 03:30:00'),
  (116, 25, 44, '2026-10-01', 1020000, '2026-10-16 03:30:00'),
  (117, 25, 43, '2026-11-01', 510000, '2026-11-16 03:30:00'),
  (118, 25, 44, '2026-11-01', 340000, '2026-11-16 03:30:00'),
  (119, 25, 43, '2026-12-01', 170000, '2026-12-15 03:30:00'),
  (120, 25, 44, '2026-12-01', 580000, '2026-12-15 03:30:00'),
  (121, 26, 9, '2026-10-01', 12400, '2026-10-16 03:30:00'),
  (122, 26, 10, '2026-10-01', 3550, '2026-10-16 03:30:00'),
  (123, 26, 9, '2026-11-01', 7100, '2026-11-16 03:30:00'),
  (124, 26, 10, '2026-11-01', 2250, '2026-11-16 03:30:00'),
  (125, 26, 9, '2026-12-01', 4500, '2026-12-15 03:30:00'),
  (126, 26, 10, '2026-12-01', 4400, '2026-12-15 03:30:00');
-- строк: 126

-- Журнал вызовов API (900 строк, 1–15 декабря 2026)
INSERT INTO request_logs (log_id, api_key_id, endpoint_id, requested_at, status_code, latency_ms, request_bytes, response_bytes, client_ip) VALUES
  (851, 5, 11, '2026-12-01 00:19:00', 200, 182, 777, 10043, '10.21.177.115'),
  (727, 14, 38, '2026-12-01 00:27:00', 404, 68, 1451, 897, '10.31.197.159'),
  (728, 6, 19, '2026-12-01 00:57:00', 200, 191, 1590, 24354, '10.60.185.141'),
  (480, 8, 21, '2026-12-01 01:01:00', 200, 216, 336, 23348, '10.59.158.98'),
  (141, 24, 23, '2026-12-01 01:03:00', 400, 81, 1562, 833, '10.21.62.170'),
  (448, 17, 30, '2026-12-01 01:43:00', 200, 74, 1255, 10431, '10.10.165.64'),
  (661, 4, 13, '2026-12-01 02:11:00', 404, 31, 180, 728, '10.50.117.217'),
  (785, 5, 11, '2026-12-01 02:15:00', 200, 178, 1886, 25097, '10.6.93.57'),
  (589, 23, 11, '2026-12-01 03:01:00', 500, 1282, 402, 373, '10.13.13.186'),
  (449, 5, 10, '2026-12-01 04:08:00', 200, 197, 1414, 21562, '10.7.72.150'),
  (624, 20, 9, '2026-12-01 04:10:00', 200, 159, 396, 2355, '10.10.150.173'),
  (713, 6, 18, '2026-12-01 04:34:00', 200, 203, 1594, 2720, '10.41.54.56'),
  (606, 27, 34, '2026-12-01 05:04:00', 200, 104, 1786, 5688, '10.39.180.169'),
  (89, 15, 6, '2026-12-01 05:12:00', 200, 135, 1298, 12005, '10.32.70.28'),
  (155, 16, 10, '2026-12-01 05:28:00', 200, 189, 559, 9458, '10.36.112.50'),
  (467, 1, 3, '2026-12-01 05:54:00', 200, 240, 1747, 5431, '10.55.0.254'),
  (163, 9, 25, '2026-12-01 06:11:00', 200, 98, 1007, 1308, '10.41.163.25'),
  (710, 9, 23, '2026-12-01 06:28:00', 200, 18, 2229, 16720, '10.42.133.221'),
  (419, 26, 11, '2026-12-01 06:34:00', 200, 88, 1555, 17815, '10.38.79.207'),
  (550, 17, 31, '2026-12-01 06:45:00', 200, 213, 2194, 5390, '10.17.195.51'),
  (275, 9, 23, '2026-12-01 07:08:00', 200, 40, 1994, 5998, '10.54.70.158'),
  (515, 1, 3, '2026-12-01 07:13:00', 200, 178, 485, 10578, '10.7.232.105'),
  (333, 11, 33, '2026-12-01 07:55:00', 401, 49, 864, 222, '10.37.216.12'),
  (479, 19, 2, '2026-12-01 07:56:00', 400, 20, 295, 185, '10.42.110.100'),
  (684, 27, 34, '2026-12-01 07:59:00', 200, 201, 1867, 15727, '10.16.12.209'),
  (846, 5, 11, '2026-12-01 08:10:00', 200, 192, 1397, 9623, '10.23.41.24'),
  (641, 28, 9, '2026-12-01 08:26:00', 200, 163, 686, 15000, '10.12.201.24'),
  (656, 22, 9, '2026-12-01 08:44:00', 200, 90, 1293, 9786, '10.42.148.144'),
  (580, 1, 4, '2026-12-01 09:01:00', 200, 21, 1209, 21363, '10.42.32.230'),
  (657, 1, 2, '2026-12-01 09:26:00', 200, 220, 2333, 14455, '10.10.24.36'),
  (454, 27, 32, '2026-12-01 10:00:00', 200, 129, 1504, 5669, '10.15.20.194'),
  (688, 15, 6, '2026-12-01 10:37:00', 200, 215, 1638, 9360, '10.7.92.13'),
  (659, 28, 8, '2026-12-01 10:38:00', 200, 104, 2015, 11575, '10.38.164.188'),
  (375, 5, 10, '2026-12-01 10:42:00', 200, 131, 1505, 7790, '10.3.255.242'),
  (134, 6, 16, '2026-12-01 11:14:00', 200, 126, 436, 14876, '10.32.31.115'),
  (113, 27, 34, '2026-12-01 11:28:00', 200, 78, 653, 12761, '10.57.125.242'),
  (259, 19, 3, '2026-12-01 12:32:00', 200, 197, 1354, 5566, '10.27.197.166'),
  (760, 1, 4, '2026-12-01 13:28:00', 200, 35, 563, 19580, '10.15.178.68'),
  (199, 8, 22, '2026-12-01 13:34:00', 500, 1112, 240, 660, '10.47.68.181'),
  (201, 10, 27, '2026-12-01 13:47:00', 200, 192, 1674, 1847, '10.25.30.225'),
  (424, 17, 31, '2026-12-01 14:26:00', 200, 137, 1331, 17252, '10.40.43.154'),
  (338, 18, 15, '2026-12-01 14:49:00', 200, 147, 2207, 10146, '10.22.134.147'),
  (507, 19, 4, '2026-12-01 14:53:00', 200, 161, 1624, 14852, '10.26.113.50'),
  (240, 15, 7, '2026-12-01 15:00:00', 201, 189, 700, 21315, '10.48.191.39'),
  (861, 13, 36, '2026-12-01 15:56:00', 200, 87, 922, 21374, '10.57.239.176'),
  (231, 27, 32, '2026-12-01 16:05:00', 200, 148, 703, 5876, '10.55.6.219'),
  (808, 14, 39, '2026-12-01 16:31:00', 200, 203, 748, 13427, '10.55.212.170'),
  (724, 16, 11, '2026-12-01 16:34:00', 200, 112, 584, 2192, '10.43.203.179'),
  (773, 20, 9, '2026-12-01 17:01:00', 404, 39, 1618, 774, '10.7.119.199'),
  (185, 15, 6, '2026-12-01 17:57:00', 200, 97, 2331, 16900, '10.31.229.178'),
  (139, 17, 30, '2026-12-01 18:35:00', 200, 82, 2339, 15476, '10.19.211.190'),
  (832, 13, 36, '2026-12-01 18:42:00', 200, 64, 1451, 18147, '10.23.178.74'),
  (655, 14, 40, '2026-12-01 18:46:00', 401, 76, 1541, 399, '10.56.3.66'),
  (623, 19, 2, '2026-12-01 19:18:00', 200, 208, 661, 14421, '10.23.65.108'),
  (790, 2, 2, '2026-12-01 19:19:00', 200, 109, 668, 16132, '10.19.251.128'),
  (304, 10, 27, '2026-12-01 19:30:00', 200, 138, 967, 1271, '10.33.4.146'),
  (432, 5, 12, '2026-12-01 19:31:00', 200, 233, 891, 16750, '10.59.42.150'),
  (103, 11, 32, '2026-12-01 19:50:00', 200, 233, 653, 15060, '10.36.18.92'),
  (626, 14, 39, '2026-12-01 20:00:00', 200, 217, 1216, 7252, '10.52.78.219'),
  (435, 6, 19, '2026-12-01 20:13:00', 200, 237, 1471, 11026, '10.18.10.137'),
  (821, 8, 20, '2026-12-01 20:24:00', 200, 18, 2361, 8783, '10.40.163.20'),
  (816, 23, 10, '2026-12-01 20:47:00', 200, 206, 376, 21708, '10.4.217.237'),
  (512, 15, 6, '2026-12-01 21:05:00', 200, 131, 1021, 16211, '10.55.134.6'),
  (837, 23, 12, '2026-12-01 21:24:00', 200, 113, 620, 5163, '10.13.207.212'),
  (804, 27, 32, '2026-12-01 22:47:00', 200, 48, 1797, 23967, '10.10.211.37'),
  (877, 23, 12, '2026-12-01 23:12:00', 404, 41, 590, 146, '10.31.141.184'),
  (347, 20, 8, '2026-12-02 00:07:00', 200, 69, 726, 1435, '10.40.105.16'),
  (744, 15, 5, '2026-12-02 00:40:00', 200, 151, 1784, 9690, '10.31.145.10'),
  (584, 27, 33, '2026-12-02 01:16:00', 200, 71, 1590, 23594, '10.5.206.172'),
  (545, 22, 8, '2026-12-02 01:43:00', 200, 171, 2055, 14504, '10.49.66.186'),
  (162, 13, 35, '2026-12-02 01:51:00', 400, 42, 1961, 212, '10.57.103.168'),
  (354, 1, 4, '2026-12-02 02:07:00', 200, 122, 1670, 15012, '10.27.32.33'),
  (24, 26, 12, '2026-12-02 02:19:00', 200, 211, 952, 16254, '10.46.10.34'),
  (415, 1, 3, '2026-12-02 02:39:00', 200, 211, 1338, 10074, '10.19.197.5'),
  (8, 10, 26, '2026-12-02 02:41:00', 404, 71, 600, 854, '10.40.219.121'),
  (726, 23, 10, '2026-12-02 02:51:00', 200, 125, 1173, 20065, '10.8.167.193'),
  (352, 8, 22, '2026-12-02 03:17:00', 200, 116, 1933, 4169, '10.10.5.166'),
  (410, 22, 8, '2026-12-02 03:41:00', 200, 48, 2083, 8245, '10.42.180.145'),
  (510, 9, 24, '2026-12-02 04:30:00', 200, 151, 951, 10089, '10.60.67.79'),
  (603, 15, 6, '2026-12-02 05:27:00', 200, 136, 945, 3705, '10.52.58.209'),
  (203, 18, 15, '2026-12-02 05:47:00', 200, 77, 1126, 24966, '10.41.73.88'),
  (241, 24, 23, '2026-12-02 06:35:00', 200, 61, 1557, 13024, '10.21.253.146'),
  (37, 13, 36, '2026-12-02 07:28:00', 200, 129, 276, 9621, '10.45.169.75'),
  (469, 26, 11, '2026-12-02 07:36:00', 200, 138, 2304, 8196, '10.42.78.234'),
  (814, 24, 25, '2026-12-02 07:53:00', 200, 132, 198, 12384, '10.30.88.249'),
  (740, 8, 21, '2026-12-02 08:28:00', 200, 166, 971, 6594, '10.14.233.214'),
  (600, 19, 4, '2026-12-02 09:06:00', 200, 83, 1822, 25636, '10.11.238.41'),
  (79, 27, 34, '2026-12-02 09:21:00', 200, 239, 321, 9587, '10.51.153.241'),
  (234, 11, 32, '2026-12-02 10:14:00', 200, 216, 1978, 9351, '10.28.197.70'),
  (535, 4, 15, '2026-12-02 10:50:00', 200, 137, 1018, 3379, '10.41.174.61'),
  (853, 26, 10, '2026-12-02 11:06:00', 200, 30, 1064, 24050, '10.16.97.222'),
  (860, 8, 20, '2026-12-02 11:34:00', 200, 129, 238, 14943, '10.16.93.83'),
  (131, 1, 1, '2026-12-02 12:13:00', 200, 186, 797, 15503, '10.41.211.26'),
  (875, 22, 8, '2026-12-02 12:40:00', 200, 155, 2179, 21767, '10.1.101.210'),
  (177, 18, 14, '2026-12-02 12:45:00', 200, 152, 2273, 14539, '10.48.160.108'),
  (350, 10, 26, '2026-12-02 12:50:00', 200, 153, 571, 9010, '10.50.159.224'),
  (23, 10, 28, '2026-12-02 13:57:00', 200, 26, 980, 21608, '10.59.88.12'),
  (273, 14, 38, '2026-12-02 14:01:00', 200, 65, 1250, 25869, '10.20.233.18'),
  (248, 18, 15, '2026-12-02 15:08:00', 200, 230, 1904, 2512, '10.59.7.19'),
  (747, 28, 9, '2026-12-02 15:10:00', 400, 89, 1218, 328, '10.12.216.188'),
  (555, 22, 8, '2026-12-02 15:23:00', 200, 38, 767, 12507, '10.57.21.220'),
  (691, 14, 38, '2026-12-02 15:46:00', 200, 192, 826, 23515, '10.55.126.95'),
  (263, 28, 9, '2026-12-02 16:59:00', 200, 229, 456, 7953, '10.42.129.12'),
  (398, 6, 19, '2026-12-02 17:05:00', 200, 141, 2378, 10664, '10.41.248.20'),
  (730, 18, 14, '2026-12-02 18:15:00', 200, 156, 670, 24413, '10.5.102.39'),
  (91, 11, 34, '2026-12-02 19:03:00', 200, 106, 2332, 17777, '10.7.141.76'),
  (612, 6, 16, '2026-12-02 19:26:00', 201, 178, 642, 14386, '10.8.186.145'),
  (298, 27, 33, '2026-12-02 19:33:00', 200, 162, 1488, 24304, '10.56.184.159'),
  (187, 15, 5, '2026-12-02 19:47:00', 200, 25, 1184, 17167, '10.16.19.13'),
  (743, 27, 34, '2026-12-02 20:31:00', 200, 148, 2167, 25986, '10.37.41.227'),
  (342, 18, 13, '2026-12-02 21:46:00', 200, 157, 968, 20046, '10.40.173.99'),
  (768, 20, 8, '2026-12-02 23:19:00', 200, 60, 2136, 5573, '10.48.247.183'),
  (232, 19, 1, '2026-12-02 23:46:00', 200, 223, 1918, 20605, '10.10.133.80'),
  (310, 27, 34, '2026-12-02 23:57:00', 200, 148, 1602, 18077, '10.50.99.133'),
  (596, 20, 8, '2026-12-03 00:03:00', 200, 32, 1147, 4438, '10.8.145.174'),
  (230, 28, 9, '2026-12-03 00:17:00', 200, 24, 2300, 20012, '10.51.255.105'),
  (108, 16, 12, '2026-12-03 00:48:00', 200, 177, 911, 6022, '10.16.84.144'),
  (6, 18, 14, '2026-12-03 01:31:00', 200, 167, 2221, 4215, '10.28.251.102'),
  (425, 19, 3, '2026-12-03 02:18:00', 200, 204, 1641, 9593, '10.27.166.154'),
  (711, 18, 13, '2026-12-03 02:25:00', 200, 237, 2052, 19136, '10.13.50.212'),
  (156, 14, 39, '2026-12-03 02:41:00', 200, 161, 635, 18209, '10.5.115.119'),
  (631, 1, 1, '2026-12-03 02:52:00', 200, 180, 258, 24782, '10.27.121.23'),
  (206, 5, 10, '2026-12-03 03:14:00', 200, 106, 1824, 2394, '10.30.21.6'),
  (828, 19, 3, '2026-12-03 03:33:00', 200, 153, 2095, 19518, '10.1.83.212'),
  (34, 1, 1, '2026-12-03 04:40:00', 200, 97, 683, 3475, '10.44.179.81'),
  (634, 17, 31, '2026-12-03 04:41:00', 200, 198, 1975, 1125, '10.51.28.75'),
  (562, 10, 28, '2026-12-03 05:05:00', 500, 1842, 582, 271, '10.55.193.40'),
  (557, 6, 16, '2026-12-03 05:17:00', 404, 23, 1814, 363, '10.52.160.212'),
  (135, 19, 3, '2026-12-03 05:49:00', 500, 1143, 1933, 775, '10.5.130.183'),
  (49, 11, 32, '2026-12-03 07:01:00', 500, 1289, 1436, 706, '10.3.201.98'),
  (31, 22, 8, '2026-12-03 07:24:00', 200, 42, 1966, 6012, '10.7.30.195'),
  (869, 2, 4, '2026-12-03 07:35:00', 200, 168, 741, 18875, '10.23.122.187'),
  (307, 13, 37, '2026-12-03 07:59:00', 200, 121, 544, 9429, '10.44.69.44'),
  (532, 9, 24, '2026-12-03 09:11:00', 200, 115, 2378, 15023, '10.19.185.179'),
  (585, 27, 34, '2026-12-03 09:13:00', 200, 203, 2286, 19527, '10.21.253.136'),
  (212, 22, 8, '2026-12-03 09:32:00', 200, 73, 623, 13078, '10.5.21.50'),
  (732, 26, 10, '2026-12-03 10:56:00', 200, 135, 649, 21235, '10.18.95.117'),
  (602, 20, 9, '2026-12-03 11:20:00', 200, 48, 1343, 21692, '10.38.216.207'),
  (30, 22, 8, '2026-12-03 11:54:00', 200, 89, 1058, 19072, '10.19.137.172'),
  (501, 1, 1, '2026-12-03 12:12:00', 200, 49, 1550, 18252, '10.19.209.133'),
  (686, 17, 31, '2026-12-03 12:31:00', 201, 170, 1510, 11309, '10.16.92.13'),
  (266, 18, 15, '2026-12-03 13:42:00', 400, 23, 1324, 834, '10.25.204.76'),
  (393, 17, 31, '2026-12-03 13:47:00', 200, 114, 1569, 615, '10.22.74.105'),
  (302, 14, 40, '2026-12-03 14:00:00', 404, 87, 1071, 886, '10.56.242.104'),
  (485, 6, 17, '2026-12-03 14:36:00', 200, 50, 2279, 11591, '10.60.179.23'),
  (246, 20, 9, '2026-12-03 14:56:00', 400, 74, 659, 120, '10.8.106.206'),
  (365, 5, 12, '2026-12-03 15:03:00', 201, 118, 1267, 9697, '10.23.178.142'),
  (491, 19, 4, '2026-12-03 15:41:00', 200, 52, 1424, 5158, '10.24.198.209'),
  (654, 8, 20, '2026-12-03 16:06:00', 200, 145, 1880, 12241, '10.8.60.137'),
  (214, 15, 7, '2026-12-03 16:20:00', 200, 154, 741, 20099, '10.42.128.211'),
  (61, 11, 33, '2026-12-03 16:21:00', 200, 233, 2000, 9038, '10.10.137.60'),
  (169, 5, 11, '2026-12-03 16:21:00', 200, 75, 1030, 9518, '10.14.235.245'),
  (280, 14, 38, '2026-12-03 16:46:00', 200, 71, 2223, 21203, '10.33.231.49'),
  (239, 20, 8, '2026-12-03 16:50:00', 200, 162, 1298, 24759, '10.60.250.24'),
  (36, 18, 14, '2026-12-03 17:13:00', 200, 238, 2233, 22728, '10.60.128.100'),
  (95, 24, 25, '2026-12-03 17:21:00', 200, 237, 1551, 23902, '10.10.157.246'),
  (614, 27, 33, '2026-12-03 17:28:00', 200, 91, 337, 25599, '10.6.212.163'),
  (576, 13, 37, '2026-12-03 17:37:00', 200, 198, 1542, 7305, '10.60.232.68'),
  (693, 2, 4, '2026-12-03 17:43:00', 500, 1144, 410, 575, '10.28.147.27'),
  (16, 9, 23, '2026-12-03 17:58:00', 200, 210, 1279, 22304, '10.49.182.40'),
  (66, 10, 28, '2026-12-03 17:59:00', 200, 86, 1517, 982, '10.50.107.203'),
  (764, 9, 23, '2026-12-03 18:04:00', 200, 58, 1361, 13991, '10.11.72.89'),
  (170, 27, 32, '2026-12-03 18:13:00', 200, 153, 2124, 11905, '10.12.201.231'),
  (625, 9, 24, '2026-12-03 18:25:00', 500, 1584, 500, 769, '10.14.133.186'),
  (780, 2, 3, '2026-12-03 18:26:00', 200, 192, 946, 21251, '10.19.103.15'),
  (867, 13, 36, '2026-12-03 19:48:00', 200, 152, 885, 5686, '10.42.84.115'),
  (595, 8, 22, '2026-12-03 20:38:00', 200, 195, 2149, 9554, '10.2.240.28'),
  (40, 17, 31, '2026-12-03 20:58:00', 200, 116, 1724, 8241, '10.50.215.170'),
  (208, 11, 32, '2026-12-03 21:04:00', 200, 216, 1799, 10836, '10.56.164.9'),
  (792, 18, 13, '2026-12-03 21:36:00', 200, 92, 415, 6201, '10.34.180.49'),
  (384, 13, 35, '2026-12-03 21:41:00', 200, 28, 2223, 15734, '10.9.163.210'),
  (681, 4, 13, '2026-12-03 22:20:00', 200, 24, 2073, 22271, '10.2.226.69'),
  (193, 19, 1, '2026-12-03 22:23:00', 500, 2497, 1898, 245, '10.24.61.35'),
  (531, 1, 1, '2026-12-03 22:25:00', 200, 219, 422, 5468, '10.55.98.207'),
  (473, 14, 39, '2026-12-03 22:53:00', 200, 89, 2137, 13291, '10.58.223.166'),
  (110, 4, 15, '2026-12-03 23:09:00', 404, 77, 2296, 369, '10.53.242.223'),
  (819, 8, 20, '2026-12-03 23:32:00', 401, 80, 1388, 555, '10.33.169.4'),
  (564, 24, 24, '2026-12-03 23:43:00', 200, 228, 228, 15875, '10.29.247.189'),
  (549, 8, 22, '2026-12-03 23:47:00', 200, 142, 879, 17349, '10.5.225.127'),
  (628, 4, 13, '2026-12-04 00:27:00', 200, 44, 408, 8963, '10.52.231.179'),
  (377, 5, 11, '2026-12-04 00:35:00', 201, 49, 2097, 5926, '10.9.154.189'),
  (530, 28, 9, '2026-12-04 00:58:00', 200, 131, 2297, 21534, '10.56.255.221'),
  (718, 15, 6, '2026-12-04 01:07:00', 200, 183, 1624, 20079, '10.37.175.86'),
  (251, 26, 12, '2026-12-04 01:08:00', 200, 30, 883, 11904, '10.19.19.219'),
  (752, 11, 33, '2026-12-04 01:08:00', 200, 222, 892, 9095, '10.19.123.197'),
  (355, 17, 30, '2026-12-04 01:24:00', 200, 40, 1009, 22202, '10.42.51.32'),
  (337, 8, 22, '2026-12-04 01:29:00', 404, 28, 1357, 700, '10.12.58.170'),
  (159, 26, 12, '2026-12-04 01:53:00', 200, 91, 2368, 2012, '10.36.176.217'),
  (587, 6, 18, '2026-12-04 01:54:00', 200, 29, 1238, 25162, '10.3.78.105'),
  (494, 17, 29, '2026-12-04 02:38:00', 200, 75, 823, 11505, '10.36.101.140'),
  (682, 16, 12, '2026-12-04 02:38:00', 200, 124, 1108, 18268, '10.28.141.224'),
  (149, 16, 10, '2026-12-04 02:46:00', 200, 231, 278, 25186, '10.50.146.105'),
  (400, 26, 10, '2026-12-04 02:47:00', 200, 103, 949, 20218, '10.22.100.237'),
  (157, 22, 9, '2026-12-04 03:11:00', 200, 67, 1212, 22784, '10.8.199.65'),
  (257, 17, 31, '2026-12-04 03:12:00', 200, 64, 2364, 9321, '10.21.222.20'),
  (282, 18, 13, '2026-12-04 03:29:00', 200, 60, 1287, 12535, '10.9.249.123'),
  (190, 2, 1, '2026-12-04 03:31:00', 200, 28, 2273, 23482, '10.6.76.199'),
  (811, 15, 7, '2026-12-04 03:47:00', 200, 41, 848, 18432, '10.40.199.153'),
  (513, 27, 32, '2026-12-04 04:10:00', 200, 234, 1378, 20985, '10.19.28.181'),
  (363, 20, 9, '2026-12-04 04:29:00', 200, 101, 1259, 1550, '10.7.164.229'),
  (401, 28, 8, '2026-12-04 04:45:00', 201, 177, 1059, 3794, '10.4.174.26'),
  (759, 27, 34, '2026-12-04 05:30:00', 200, 45, 455, 19018, '10.51.88.152'),
  (771, 15, 5, '2026-12-04 05:36:00', 200, 205, 940, 15032, '10.49.127.111'),
  (800, 4, 14, '2026-12-04 06:04:00', 200, 95, 1916, 17140, '10.45.14.245'),
  (675, 1, 2, '2026-12-04 06:07:00', 200, 105, 1988, 10760, '10.24.193.109'),
  (892, 15, 7, '2026-12-04 06:21:00', 200, 231, 254, 23810, '10.25.183.243'),
  (805, 28, 8, '2026-12-04 06:25:00', 200, 225, 1485, 12320, '10.52.84.153'),
  (503, 20, 9, '2026-12-04 06:58:00', 200, 84, 303, 14104, '10.46.215.61'),
  (213, 26, 10, '2026-12-04 07:00:00', 200, 18, 820, 3963, '10.23.81.1'),
  (517, 14, 39, '2026-12-04 07:21:00', 200, 187, 1844, 20553, '10.51.132.31'),
  (708, 13, 35, '2026-12-04 07:36:00', 200, 74, 243, 15124, '10.13.167.115'),
  (610, 6, 18, '2026-12-04 07:45:00', 200, 144, 1131, 5787, '10.8.130.220'),
  (290, 28, 9, '2026-12-04 07:50:00', 200, 216, 1809, 11998, '10.48.156.110'),
  (453, 8, 22, '2026-12-04 07:59:00', 200, 239, 2250, 9781, '10.38.27.118'),
  (267, 4, 13, '2026-12-04 08:04:00', 500, 1159, 2228, 394, '10.36.172.33'),
  (117, 20, 9, '2026-12-04 08:37:00', 200, 82, 263, 14959, '10.39.151.243'),
  (413, 14, 40, '2026-12-04 08:52:00', 400, 39, 291, 164, '10.30.166.197'),
  (738, 18, 13, '2026-12-04 10:11:00', 400, 16, 1057, 349, '10.10.65.223'),
  (755, 5, 11, '2026-12-04 10:35:00', 200, 216, 1253, 14260, '10.32.249.187'),
  (22, 24, 23, '2026-12-04 12:02:00', 200, 70, 1956, 20825, '10.22.234.154'),
  (81, 2, 2, '2026-12-04 12:02:00', 200, 177, 2185, 18293, '10.2.153.57'),
  (498, 2, 1, '2026-12-04 12:07:00', 200, 141, 509, 10911, '10.20.245.135'),
  (658, 10, 27, '2026-12-04 12:45:00', 200, 55, 1883, 19012, '10.55.112.13'),
  (414, 5, 11, '2026-12-04 12:49:00', 200, 25, 915, 9738, '10.6.5.144'),
  (68, 1, 1, '2026-12-04 13:06:00', 200, 74, 2078, 7162, '10.39.87.181'),
  (590, 26, 10, '2026-12-04 13:29:00', 400, 31, 902, 566, '10.47.203.180'),
  (220, 4, 15, '2026-12-04 13:32:00', 200, 235, 2187, 10572, '10.17.227.104'),
  (305, 2, 4, '2026-12-04 13:32:00', 200, 75, 719, 14196, '10.18.142.84'),
  (753, 23, 11, '2026-12-04 13:51:00', 200, 41, 699, 15682, '10.39.181.32'),
  (605, 2, 1, '2026-12-04 14:30:00', 200, 240, 1185, 10236, '10.36.164.17'),
  (450, 11, 32, '2026-12-04 15:33:00', 200, 214, 1395, 9529, '10.21.202.88'),
  (809, 26, 10, '2026-12-04 15:52:00', 200, 48, 2062, 5611, '10.6.202.185'),
  (198, 27, 34, '2026-12-04 15:56:00', 200, 75, 1845, 13361, '10.52.77.133'),
  (840, 24, 23, '2026-12-04 16:02:00', 400, 27, 425, 878, '10.45.153.59'),
  (865, 16, 12, '2026-12-04 16:07:00', 404, 89, 324, 529, '10.18.247.219'),
  (51, 2, 2, '2026-12-04 16:35:00', 201, 93, 2396, 9757, '10.23.68.250'),
  (874, 2, 1, '2026-12-04 16:36:00', 200, 162, 2120, 25913, '10.21.16.248'),
  (433, 6, 19, '2026-12-04 17:34:00', 400, 38, 1136, 795, '10.11.201.211'),
  (252, 26, 12, '2026-12-04 17:42:00', 401, 13, 2244, 758, '10.53.30.73'),
  (720, 28, 9, '2026-12-04 17:48:00', 200, 101, 1635, 23421, '10.36.183.58'),
  (843, 2, 1, '2026-12-04 17:52:00', 200, 230, 2121, 17427, '10.49.79.179'),
  (496, 16, 11, '2026-12-04 18:07:00', 400, 75, 1450, 307, '10.38.245.59'),
  (801, 28, 9, '2026-12-04 18:26:00', 200, 45, 1653, 13070, '10.48.72.211'),
  (829, 11, 33, '2026-12-04 18:35:00', 200, 71, 730, 12924, '10.10.242.248'),
  (571, 19, 1, '2026-12-04 18:39:00', 200, 171, 1314, 2007, '10.2.146.240'),
  (100, 24, 25, '2026-12-04 18:51:00', 401, 20, 1689, 342, '10.38.38.142'),
  (880, 6, 16, '2026-12-04 18:51:00', 200, 39, 2100, 6487, '10.2.176.97'),
  (420, 1, 3, '2026-12-04 18:56:00', 200, 87, 1903, 17873, '10.32.7.20'),
  (224, 27, 34, '2026-12-04 19:02:00', 200, 234, 2163, 15624, '10.7.5.160'),
  (834, 6, 19, '2026-12-04 19:37:00', 200, 136, 2166, 11369, '10.38.38.146'),
  (120, 13, 36, '2026-12-04 19:50:00', 200, 158, 305, 7103, '10.14.150.183'),
  (399, 2, 3, '2026-12-04 19:51:00', 200, 48, 2283, 9181, '10.32.190.87'),
  (105, 13, 35, '2026-12-04 19:56:00', 200, 89, 1018, 639, '10.19.22.121'),
  (646, 1, 3, '2026-12-04 20:12:00', 200, 173, 640, 23336, '10.17.74.194'),
  (701, 18, 15, '2026-12-04 20:12:00', 200, 131, 1418, 24292, '10.24.17.244'),
  (552, 1, 3, '2026-12-04 20:17:00', 200, 54, 359, 19518, '10.41.93.35'),
  (881, 19, 2, '2026-12-04 21:22:00', 200, 108, 2205, 25297, '10.22.75.215'),
  (825, 23, 11, '2026-12-04 21:24:00', 200, 164, 2314, 12979, '10.32.210.193'),
  (237, 6, 18, '2026-12-04 22:04:00', 200, 169, 324, 7281, '10.14.86.19'),
  (283, 5, 10, '2026-12-04 22:48:00', 200, 87, 1211, 847, '10.19.114.211'),
  (477, 9, 23, '2026-12-04 23:11:00', 200, 202, 1089, 24235, '10.2.125.14'),
  (722, 2, 4, '2026-12-04 23:20:00', 200, 100, 1191, 8833, '10.51.180.63'),
  (447, 27, 32, '2026-12-04 23:26:00', 200, 205, 841, 6833, '10.12.138.81'),
  (217, 6, 17, '2026-12-04 23:33:00', 401, 71, 1726, 329, '10.32.237.125'),
  (115, 1, 3, '2026-12-04 23:51:00', 200, 169, 577, 8351, '10.43.241.193'),
  (123, 18, 13, '2026-12-04 23:54:00', 200, 27, 980, 10240, '10.11.220.172'),
  (445, 10, 27, '2026-12-04 23:56:00', 200, 84, 587, 25563, '10.58.174.208'),
  (382, 5, 10, '2026-12-05 00:16:00', 200, 172, 1735, 21049, '10.23.213.171'),
  (854, 15, 7, '2026-12-05 01:01:00', 200, 84, 1301, 16552, '10.5.77.210'),
  (293, 14, 39, '2026-12-05 01:31:00', 200, 70, 1275, 17491, '10.35.118.13'),
  (458, 28, 8, '2026-12-05 01:47:00', 200, 127, 1711, 21377, '10.16.198.66'),
  (53, 20, 8, '2026-12-05 02:05:00', 200, 55, 851, 1331, '10.57.59.132'),
  (696, 24, 24, '2026-12-05 02:08:00', 200, 71, 2153, 6750, '10.57.18.92'),
  (621, 1, 3, '2026-12-05 02:18:00', 200, 136, 1260, 7154, '10.34.133.135'),
  (779, 24, 25, '2026-12-05 02:37:00', 200, 107, 2246, 13050, '10.28.3.99'),
  (841, 2, 2, '2026-12-05 02:53:00', 200, 96, 475, 15625, '10.57.111.195'),
  (345, 15, 5, '2026-12-05 03:31:00', 201, 174, 2191, 20964, '10.53.232.236'),
  (578, 24, 23, '2026-12-05 04:04:00', 200, 145, 680, 3760, '10.28.200.65'),
  (407, 17, 31, '2026-12-05 04:08:00', 200, 164, 1736, 24139, '10.25.153.187'),
  (364, 17, 30, '2026-12-05 04:10:00', 200, 126, 632, 2799, '10.55.94.174'),
  (41, 10, 26, '2026-12-05 04:11:00', 200, 187, 2397, 22805, '10.36.203.228'),
  (444, 8, 22, '2026-12-05 04:28:00', 200, 113, 2185, 20872, '10.4.43.119'),
  (607, 19, 1, '2026-12-05 05:07:00', 200, 35, 2215, 21573, '10.42.139.160'),
  (70, 17, 29, '2026-12-05 05:10:00', 200, 149, 1127, 15826, '10.43.174.88'),
  (32, 15, 7, '2026-12-05 05:18:00', 200, 45, 2255, 10674, '10.18.32.75'),
  (344, 10, 27, '2026-12-05 05:23:00', 200, 149, 2024, 12403, '10.13.19.9'),
  (568, 15, 6, '2026-12-05 05:58:00', 200, 20, 2347, 1895, '10.46.104.54'),
  (451, 9, 25, '2026-12-05 06:35:00', 404, 72, 767, 331, '10.41.82.132'),
  (497, 10, 28, '2026-12-05 06:52:00', 200, 61, 230, 5779, '10.10.86.249'),
  (669, 6, 19, '2026-12-05 07:29:00', 200, 156, 1806, 1025, '10.10.125.191'),
  (132, 26, 10, '2026-12-05 08:08:00', 201, 159, 2169, 11570, '10.39.92.32'),
  (315, 13, 35, '2026-12-05 08:24:00', 200, 198, 1893, 23431, '10.25.22.47'),
  (153, 6, 19, '2026-12-05 08:41:00', 200, 207, 2072, 17565, '10.40.77.53'),
  (770, 17, 29, '2026-12-05 09:37:00', 200, 196, 1823, 19588, '10.43.31.87'),
  (87, 9, 25, '2026-12-05 10:44:00', 200, 38, 1629, 23822, '10.44.80.30'),
  (715, 17, 30, '2026-12-05 10:50:00', 200, 72, 1647, 14211, '10.41.64.138'),
  (285, 13, 35, '2026-12-05 11:30:00', 200, 41, 2276, 25414, '10.14.51.164'),
  (648, 28, 9, '2026-12-05 12:07:00', 200, 137, 2005, 8865, '10.46.121.47'),
  (439, 17, 31, '2026-12-05 12:18:00', 200, 169, 1595, 525, '10.40.107.66'),
  (171, 26, 10, '2026-12-05 12:38:00', 200, 95, 914, 10484, '10.49.220.74'),
  (815, 1, 2, '2026-12-05 13:02:00', 200, 19, 2074, 3658, '10.31.129.216'),
  (46, 11, 33, '2026-12-05 13:45:00', 200, 135, 2054, 18382, '10.52.242.230'),
  (640, 5, 12, '2026-12-05 13:46:00', 400, 82, 1753, 322, '10.27.80.123'),
  (475, 8, 22, '2026-12-05 15:12:00', 200, 74, 1609, 25572, '10.43.38.166'),
  (192, 28, 8, '2026-12-05 15:17:00', 200, 148, 456, 24475, '10.57.97.51'),
  (493, 1, 4, '2026-12-05 15:34:00', 200, 68, 1990, 8774, '10.21.69.238'),
  (900, 15, 7, '2026-12-05 15:36:00', 201, 113, 1097, 23527, '10.51.63.60'),
  (893, 17, 30, '2026-12-05 16:30:00', 200, 86, 1133, 16528, '10.39.24.6'),
  (465, 13, 36, '2026-12-05 16:46:00', 200, 223, 1805, 20442, '10.57.129.53'),
  (122, 22, 9, '2026-12-05 17:24:00', 200, 95, 2384, 12787, '10.45.134.89'),
  (161, 28, 8, '2026-12-05 17:30:00', 200, 84, 1877, 2754, '10.31.161.73'),
  (766, 18, 15, '2026-12-05 18:27:00', 400, 50, 1059, 462, '10.17.210.28'),
  (716, 10, 27, '2026-12-05 18:56:00', 200, 57, 1697, 1592, '10.6.251.112'),
  (215, 5, 12, '2026-12-05 19:22:00', 200, 163, 252, 17724, '10.9.109.254'),
  (707, 28, 9, '2026-12-05 19:44:00', 200, 118, 727, 747, '10.35.101.8'),
  (207, 8, 20, '2026-12-05 20:28:00', 200, 213, 1788, 20107, '10.58.171.53'),
  (258, 20, 9, '2026-12-05 21:04:00', 200, 183, 1589, 13472, '10.6.110.96'),
  (536, 5, 10, '2026-12-05 21:07:00', 200, 233, 2094, 3968, '10.31.212.95'),
  (76, 5, 12, '2026-12-05 21:19:00', 200, 79, 1038, 14457, '10.33.64.132'),
  (518, 17, 31, '2026-12-05 21:25:00', 200, 32, 2372, 8384, '10.38.222.77'),
  (388, 5, 11, '2026-12-05 21:26:00', 200, 105, 1835, 9309, '10.45.38.10'),
  (440, 27, 32, '2026-12-05 21:49:00', 200, 22, 1500, 10312, '10.5.231.173'),
  (321, 5, 11, '2026-12-05 22:27:00', 200, 124, 2244, 16170, '10.2.239.129'),
  (527, 10, 27, '2026-12-05 23:05:00', 200, 199, 1641, 11273, '10.44.23.46'),
  (73, 16, 11, '2026-12-05 23:13:00', 200, 226, 1862, 2515, '10.47.152.252'),
  (25, 26, 12, '2026-12-05 23:27:00', 200, 150, 744, 5655, '10.43.95.100'),
  (463, 8, 20, '2026-12-05 23:42:00', 200, 34, 622, 8974, '10.23.132.160'),
  (670, 26, 12, '2026-12-05 23:54:00', 201, 77, 833, 4972, '10.54.171.16'),
  (175, 18, 13, '2026-12-06 00:29:00', 200, 75, 1444, 20789, '10.27.238.216'),
  (261, 4, 14, '2026-12-06 01:06:00', 200, 143, 1301, 15480, '10.29.227.99'),
  (887, 5, 12, '2026-12-06 01:10:00', 200, 113, 1602, 25450, '10.43.111.223'),
  (85, 8, 20, '2026-12-06 02:41:00', 200, 144, 1051, 12601, '10.11.216.185'),
  (492, 11, 34, '2026-12-06 02:51:00', 200, 84, 1598, 12536, '10.42.212.48'),
  (179, 23, 11, '2026-12-06 03:21:00', 200, 190, 1286, 843, '10.44.145.234'),
  (735, 8, 20, '2026-12-06 03:38:00', 200, 164, 1128, 7998, '10.56.80.44'),
  (137, 17, 29, '2026-12-06 03:39:00', 200, 210, 490, 13850, '10.57.42.148'),
  (572, 23, 10, '2026-12-06 03:44:00', 200, 203, 2265, 24603, '10.30.222.118'),
  (871, 11, 33, '2026-12-06 04:17:00', 200, 186, 2138, 18148, '10.19.126.240'),
  (581, 26, 12, '2026-12-06 04:21:00', 200, 207, 2321, 4924, '10.32.165.193'),
  (632, 24, 24, '2026-12-06 04:25:00', 200, 70, 1419, 9097, '10.60.85.164'),
  (42, 11, 32, '2026-12-06 04:39:00', 200, 88, 2396, 16090, '10.27.135.246'),
  (107, 2, 3, '2026-12-06 04:40:00', 200, 136, 538, 8339, '10.3.7.106'),
  (9, 6, 19, '2026-12-06 05:01:00', 200, 49, 2051, 22495, '10.31.128.144'),
  (608, 17, 31, '2026-12-06 05:55:00', 200, 99, 1629, 12517, '10.25.173.144'),
  (784, 16, 12, '2026-12-06 06:17:00', 200, 196, 2209, 8399, '10.9.227.88'),
  (559, 2, 4, '2026-12-06 06:19:00', 200, 53, 331, 13417, '10.7.224.108'),
  (476, 22, 9, '2026-12-06 06:43:00', 200, 95, 1347, 14273, '10.17.143.218'),
  (569, 10, 26, '2026-12-06 06:59:00', 200, 214, 1731, 25401, '10.31.18.121'),
  (318, 13, 37, '2026-12-06 07:19:00', 200, 189, 1774, 22874, '10.53.96.4'),
  (822, 14, 39, '2026-12-06 07:59:00', 200, 118, 453, 9941, '10.36.148.193'),
  (599, 9, 23, '2026-12-06 08:19:00', 200, 137, 1338, 16027, '10.18.155.82'),
  (128, 1, 1, '2026-12-06 08:57:00', 200, 143, 1792, 15895, '10.53.80.112'),
  (133, 4, 14, '2026-12-06 09:16:00', 200, 137, 587, 18446, '10.51.216.193'),
  (618, 17, 29, '2026-12-06 10:36:00', 200, 154, 1067, 10991, '10.57.60.165'),
  (775, 8, 20, '2026-12-06 10:52:00', 200, 85, 1268, 12794, '10.20.58.23'),
  (558, 8, 22, '2026-12-06 11:33:00', 200, 159, 426, 13507, '10.38.139.241'),
  (99, 6, 18, '2026-12-06 11:38:00', 201, 98, 1274, 25532, '10.28.13.91'),
  (799, 28, 8, '2026-12-06 13:18:00', 200, 45, 1364, 989, '10.3.248.27'),
  (690, 16, 11, '2026-12-06 13:27:00', 200, 190, 270, 23865, '10.54.33.45'),
  (334, 19, 4, '2026-12-06 13:42:00', 200, 126, 1466, 7461, '10.23.56.178'),
  (826, 13, 35, '2026-12-06 14:33:00', 200, 205, 2040, 21983, '10.16.218.127'),
  (870, 26, 11, '2026-12-06 14:34:00', 200, 233, 1871, 17275, '10.49.46.7'),
  (679, 1, 3, '2026-12-06 15:18:00', 200, 50, 783, 21897, '10.21.54.159'),
  (409, 13, 37, '2026-12-06 15:31:00', 200, 157, 1837, 8066, '10.26.233.182'),
  (97, 2, 4, '2026-12-06 16:06:00', 200, 130, 952, 25591, '10.8.243.152'),
  (539, 1, 2, '2026-12-06 16:07:00', 200, 216, 2129, 1955, '10.34.230.209'),
  (470, 16, 12, '2026-12-06 16:25:00', 404, 56, 2037, 770, '10.26.159.217'),
  (582, 20, 8, '2026-12-06 17:43:00', 200, 240, 2293, 8043, '10.58.151.37'),
  (522, 24, 24, '2026-12-06 18:21:00', 201, 63, 2181, 15216, '10.56.177.31'),
  (397, 2, 2, '2026-12-06 18:26:00', 200, 239, 331, 5616, '10.14.251.226'),
  (666, 27, 32, '2026-12-06 18:55:00', 200, 100, 700, 3334, '10.9.192.82'),
  (197, 18, 13, '2026-12-06 19:09:00', 200, 41, 745, 9123, '10.8.233.229'),
  (366, 26, 12, '2026-12-06 19:24:00', 200, 177, 1533, 16406, '10.4.96.71'),
  (146, 13, 37, '2026-12-06 20:33:00', 200, 73, 416, 2952, '10.15.90.13'),
  (422, 27, 34, '2026-12-06 20:56:00', 200, 210, 1243, 2043, '10.12.204.122'),
  (850, 1, 3, '2026-12-06 21:40:00', 200, 47, 246, 4801, '10.42.109.206'),
  (195, 14, 39, '2026-12-06 21:52:00', 200, 98, 411, 14263, '10.26.117.209'),
  (274, 19, 4, '2026-12-06 22:12:00', 200, 69, 1847, 21154, '10.18.21.211'),
  (588, 27, 34, '2026-12-06 22:12:00', 200, 102, 1422, 25077, '10.8.153.180'),
  (866, 6, 17, '2026-12-06 22:24:00', 401, 14, 618, 510, '10.5.102.75'),
  (33, 14, 38, '2026-12-06 22:27:00', 200, 21, 1866, 25853, '10.17.212.248'),
  (322, 28, 9, '2026-12-06 23:10:00', 200, 187, 1001, 21555, '10.48.43.117'),
  (831, 6, 16, '2026-12-06 23:10:00', 200, 78, 346, 13919, '10.54.133.163'),
  (56, 4, 14, '2026-12-06 23:23:00', 200, 183, 661, 11796, '10.31.255.31'),
  (102, 9, 23, '2026-12-06 23:27:00', 200, 61, 2329, 9129, '10.59.191.22'),
  (570, 26, 11, '2026-12-06 23:35:00', 200, 42, 2393, 16017, '10.35.162.151'),
  (58, 19, 3, '2026-12-07 00:53:00', 200, 75, 869, 11049, '10.28.169.83'),
  (650, 6, 19, '2026-12-07 01:09:00', 200, 182, 383, 14764, '10.49.112.211'),
  (181, 22, 8, '2026-12-07 01:12:00', 200, 119, 212, 6277, '10.26.47.159'),
  (295, 10, 28, '2026-12-07 02:05:00', 200, 220, 1574, 19805, '10.46.1.178'),
  (80, 8, 20, '2026-12-07 02:07:00', 404, 50, 704, 588, '10.11.95.178'),
  (348, 17, 30, '2026-12-07 02:12:00', 404, 68, 2225, 203, '10.9.120.128'),
  (412, 1, 4, '2026-12-07 02:20:00', 200, 140, 536, 25832, '10.7.13.4'),
  (11, 9, 24, '2026-12-07 02:55:00', 200, 56, 2056, 17534, '10.60.250.93'),
  (561, 19, 4, '2026-12-07 03:23:00', 200, 40, 1516, 15956, '10.32.192.223'),
  (643, 18, 13, '2026-12-07 03:24:00', 200, 44, 1441, 20043, '10.44.7.239'),
  (745, 4, 15, '2026-12-07 04:13:00', 200, 132, 1116, 15469, '10.51.78.116'),
  (389, 9, 25, '2026-12-07 04:46:00', 404, 9, 2108, 463, '10.7.84.40'),
  (553, 17, 31, '2026-12-07 05:12:00', 200, 20, 979, 22582, '10.22.46.127'),
  (511, 5, 11, '2026-12-07 05:16:00', 200, 65, 1988, 16934, '10.44.91.95'),
  (430, 27, 32, '2026-12-07 05:18:00', 200, 211, 441, 12330, '10.49.238.70'),
  (509, 26, 10, '2026-12-07 05:21:00', 200, 70, 792, 25264, '10.60.138.130'),
  (119, 4, 14, '2026-12-07 05:28:00', 200, 131, 1398, 8621, '10.29.210.121'),
  (180, 8, 22, '2026-12-07 05:31:00', 200, 89, 2063, 17366, '10.49.38.197'),
  (176, 18, 13, '2026-12-07 05:42:00', 200, 202, 1368, 23143, '10.6.23.71'),
  (767, 5, 12, '2026-12-07 06:04:00', 200, 199, 625, 3630, '10.7.212.253'),
  (221, 16, 10, '2026-12-07 06:41:00', 200, 209, 2092, 3290, '10.15.116.101'),
  (160, 10, 28, '2026-12-07 06:45:00', 200, 26, 1430, 5375, '10.18.232.101'),
  (67, 18, 15, '2026-12-07 07:13:00', 200, 112, 503, 18611, '10.45.96.138'),
  (284, 2, 4, '2026-12-07 08:14:00', 200, 58, 1446, 7129, '10.54.62.245'),
  (627, 23, 10, '2026-12-07 08:34:00', 200, 180, 763, 16618, '10.35.162.215'),
  (514, 26, 11, '2026-12-07 08:40:00', 200, 68, 2172, 9775, '10.5.163.200'),
  (178, 4, 13, '2026-12-07 08:59:00', 200, 32, 2316, 4643, '10.16.166.208'),
  (225, 24, 24, '2026-12-07 09:38:00', 200, 120, 1429, 1868, '10.57.124.118'),
  (317, 5, 11, '2026-12-07 10:04:00', 200, 188, 948, 7539, '10.41.96.118'),
  (802, 1, 4, '2026-12-07 10:05:00', 404, 35, 1587, 703, '10.55.193.209'),
  (863, 13, 37, '2026-12-07 10:45:00', 200, 50, 1342, 12014, '10.53.204.116'),
  (762, 27, 34, '2026-12-07 11:08:00', 400, 75, 823, 714, '10.51.35.70'),
  (396, 22, 8, '2026-12-07 11:53:00', 200, 227, 2214, 11421, '10.51.185.101'),
  (894, 1, 3, '2026-12-07 11:56:00', 200, 138, 886, 15023, '10.1.92.177'),
  (219, 28, 9, '2026-12-07 12:40:00', 200, 83, 754, 25182, '10.29.220.69'),
  (899, 13, 36, '2026-12-07 12:44:00', 200, 117, 226, 1520, '10.51.154.217'),
  (391, 16, 10, '2026-12-07 12:53:00', 200, 92, 1944, 5329, '10.43.210.129'),
  (5, 22, 9, '2026-12-07 13:04:00', 200, 183, 1445, 1210, '10.55.188.94'),
  (255, 20, 9, '2026-12-07 13:34:00', 200, 136, 1423, 9100, '10.58.5.86'),
  (573, 17, 29, '2026-12-07 13:39:00', 200, 25, 462, 13230, '10.18.237.170'),
  (218, 16, 10, '2026-12-07 13:53:00', 200, 110, 1428, 6015, '10.19.198.134'),
  (335, 24, 23, '2026-12-07 14:00:00', 200, 153, 2021, 13804, '10.53.44.186'),
  (719, 22, 9, '2026-12-07 15:30:00', 200, 77, 469, 2817, '10.38.225.211'),
  (781, 27, 33, '2026-12-07 16:04:00', 200, 200, 456, 4455, '10.42.42.174'),
  (499, 15, 5, '2026-12-07 16:05:00', 200, 229, 236, 25266, '10.13.239.119'),
  (372, 10, 28, '2026-12-07 16:50:00', 200, 88, 814, 472, '10.59.103.80'),
  (306, 8, 21, '2026-12-07 17:00:00', 404, 58, 225, 393, '10.14.61.12'),
  (601, 5, 12, '2026-12-07 17:05:00', 200, 178, 2261, 13749, '10.5.188.12'),
  (154, 14, 38, '2026-12-07 17:10:00', 200, 44, 971, 15680, '10.25.39.93'),
  (459, 16, 10, '2026-12-07 17:34:00', 200, 163, 1870, 3355, '10.31.135.10'),
  (288, 6, 16, '2026-12-07 18:47:00', 200, 119, 1690, 2672, '10.6.198.47'),
  (890, 23, 12, '2026-12-07 19:40:00', 200, 18, 1763, 5084, '10.1.183.128'),
  (774, 27, 34, '2026-12-07 21:51:00', 200, 79, 1734, 13050, '10.35.125.23'),
  (330, 8, 20, '2026-12-07 21:58:00', 200, 182, 222, 1873, '10.17.228.30'),
  (313, 19, 4, '2026-12-07 22:14:00', 400, 62, 2035, 643, '10.16.255.111'),
  (598, 26, 11, '2026-12-07 22:52:00', 200, 222, 2043, 22805, '10.47.41.88'),
  (597, 26, 10, '2026-12-07 23:19:00', 200, 52, 1184, 22671, '10.45.217.32'),
  (478, 11, 34, '2026-12-07 23:24:00', 200, 231, 2208, 8347, '10.54.181.238'),
  (554, 27, 32, '2026-12-07 23:45:00', 200, 108, 1768, 16841, '10.16.67.5'),
  (346, 15, 6, '2026-12-07 23:47:00', 200, 141, 517, 1585, '10.45.37.4'),
  (10, 16, 12, '2026-12-08 00:00:00', 200, 183, 2235, 23282, '10.31.205.111'),
  (609, 13, 36, '2026-12-08 01:22:00', 200, 65, 1524, 10837, '10.18.212.147'),
  (47, 27, 34, '2026-12-08 02:29:00', 200, 178, 1861, 5439, '10.32.2.244'),
  (226, 8, 20, '2026-12-08 03:08:00', 200, 80, 702, 14191, '10.25.2.123'),
  (408, 23, 12, '2026-12-08 03:57:00', 200, 134, 493, 7111, '10.24.123.187'),
  (421, 5, 10, '2026-12-08 04:01:00', 200, 231, 1570, 16055, '10.55.237.164'),
  (803, 8, 21, '2026-12-08 05:02:00', 200, 53, 1288, 1454, '10.5.40.210'),
  (884, 9, 23, '2026-12-08 05:07:00', 201, 236, 905, 22104, '10.55.253.126'),
  (617, 16, 12, '2026-12-08 05:08:00', 200, 28, 1499, 10853, '10.17.238.178'),
  (360, 5, 10, '2026-12-08 05:17:00', 401, 65, 806, 226, '10.1.124.230'),
  (44, 26, 12, '2026-12-08 05:23:00', 200, 233, 226, 20973, '10.16.240.15'),
  (797, 22, 9, '2026-12-08 05:34:00', 200, 103, 1618, 7635, '10.25.106.67'),
  (138, 24, 24, '2026-12-08 06:18:00', 200, 175, 1452, 8065, '10.48.92.136'),
  (619, 2, 3, '2026-12-08 06:37:00', 200, 83, 882, 24698, '10.15.108.34'),
  (495, 14, 38, '2026-12-08 07:25:00', 200, 154, 732, 17184, '10.28.136.176'),
  (308, 14, 38, '2026-12-08 07:27:00', 200, 37, 1802, 21574, '10.22.247.103'),
  (96, 19, 2, '2026-12-08 07:59:00', 200, 137, 1173, 13508, '10.16.160.108'),
  (111, 28, 8, '2026-12-08 08:04:00', 200, 158, 652, 4944, '10.1.194.23'),
  (324, 15, 7, '2026-12-08 08:13:00', 200, 191, 1937, 11066, '10.8.225.80'),
  (547, 28, 9, '2026-12-08 09:31:00', 200, 49, 1773, 5312, '10.58.148.52'),
  (121, 16, 10, '2026-12-08 09:43:00', 200, 43, 1121, 13020, '10.9.171.166'),
  (276, 2, 2, '2026-12-08 10:24:00', 200, 26, 1461, 17800, '10.3.243.209'),
  (21, 20, 9, '2026-12-08 11:00:00', 200, 133, 1515, 4377, '10.32.238.147'),
  (898, 9, 24, '2026-12-08 11:25:00', 200, 37, 1261, 2957, '10.38.70.77'),
  (381, 17, 31, '2026-12-08 12:11:00', 200, 118, 329, 12866, '10.55.201.197'),
  (586, 5, 10, '2026-12-08 12:19:00', 200, 201, 1854, 1803, '10.23.89.234'),
  (64, 15, 7, '2026-12-08 12:28:00', 200, 120, 888, 744, '10.18.129.34'),
  (704, 11, 34, '2026-12-08 12:31:00', 200, 61, 1073, 4301, '10.50.168.39'),
  (174, 28, 8, '2026-12-08 12:36:00', 200, 237, 976, 24637, '10.18.95.21'),
  (253, 23, 12, '2026-12-08 12:51:00', 200, 37, 1404, 6262, '10.15.248.161'),
  (521, 6, 18, '2026-12-08 13:48:00', 200, 112, 1677, 16472, '10.25.30.72'),
  (848, 17, 29, '2026-12-08 14:25:00', 200, 169, 1057, 13861, '10.17.40.30'),
  (426, 22, 9, '2026-12-08 14:37:00', 404, 44, 1781, 204, '10.37.176.128'),
  (374, 18, 13, '2026-12-08 15:08:00', 200, 116, 1529, 12787, '10.10.31.16'),
  (109, 9, 25, '2026-12-08 16:05:00', 200, 183, 871, 15739, '10.6.9.89'),
  (336, 10, 27, '2026-12-08 16:06:00', 200, 213, 2178, 23114, '10.54.54.102'),
  (125, 24, 25, '2026-12-08 16:17:00', 200, 232, 1875, 7799, '10.45.146.206'),
  (566, 10, 27, '2026-12-08 16:21:00', 200, 134, 619, 22760, '10.5.62.164'),
  (223, 17, 29, '2026-12-08 16:27:00', 200, 196, 1081, 7880, '10.14.238.238'),
  (436, 4, 15, '2026-12-08 16:40:00', 400, 68, 1116, 754, '10.49.89.146'),
  (644, 22, 8, '2026-12-08 16:48:00', 200, 214, 1660, 6313, '10.46.196.220'),
  (289, 16, 12, '2026-12-08 17:19:00', 200, 109, 422, 6206, '10.31.38.13'),
  (575, 14, 39, '2026-12-08 17:27:00', 200, 146, 1691, 5505, '10.38.168.209'),
  (538, 13, 36, '2026-12-08 17:35:00', 200, 65, 2033, 25738, '10.11.23.50'),
  (633, 10, 27, '2026-12-08 17:37:00', 200, 24, 1792, 4453, '10.31.37.143'),
  (786, 6, 19, '2026-12-08 17:43:00', 200, 80, 955, 19535, '10.35.151.218'),
  (418, 1, 2, '2026-12-08 17:53:00', 200, 38, 945, 3183, '10.51.49.121'),
  (709, 19, 1, '2026-12-08 17:56:00', 200, 223, 1799, 5852, '10.17.193.214'),
  (222, 2, 3, '2026-12-08 17:58:00', 200, 165, 1794, 12344, '10.30.5.147'),
  (746, 23, 12, '2026-12-08 18:24:00', 200, 32, 1820, 4371, '10.2.135.141'),
  (303, 5, 10, '2026-12-08 18:33:00', 200, 224, 936, 11635, '10.31.166.177'),
  (340, 8, 22, '2026-12-08 19:05:00', 400, 85, 1232, 357, '10.49.167.22'),
  (312, 4, 14, '2026-12-08 19:08:00', 200, 117, 372, 4307, '10.26.193.226'),
  (611, 19, 3, '2026-12-08 20:25:00', 200, 75, 336, 17886, '10.58.221.21'),
  (291, 1, 3, '2026-12-08 20:50:00', 200, 227, 2272, 7690, '10.4.9.251'),
  (130, 18, 15, '2026-12-08 21:30:00', 200, 178, 583, 14043, '10.16.164.80'),
  (823, 2, 3, '2026-12-08 22:34:00', 400, 82, 658, 780, '10.37.174.49'),
  (776, 1, 3, '2026-12-08 23:39:00', 200, 212, 480, 4571, '10.24.236.132'),
  (787, 15, 7, '2026-12-09 00:26:00', 200, 18, 1628, 7424, '10.37.164.117'),
  (567, 4, 13, '2026-12-09 00:57:00', 200, 79, 1717, 644, '10.29.102.216'),
  (438, 24, 23, '2026-12-09 02:20:00', 200, 85, 2166, 3801, '10.37.215.170'),
  (629, 28, 8, '2026-12-09 02:23:00', 200, 116, 1649, 15210, '10.2.0.56'),
  (502, 28, 8, '2026-12-09 02:37:00', 200, 29, 1455, 811, '10.44.209.18'),
  (4, 11, 33, '2026-12-09 02:46:00', 200, 208, 2283, 21296, '10.5.174.23'),
  (888, 5, 12, '2026-12-09 02:49:00', 200, 38, 1720, 12292, '10.41.213.234'),
  (556, 1, 4, '2026-12-09 03:05:00', 200, 24, 704, 17914, '10.1.198.76'),
  (604, 8, 22, '2026-12-09 03:20:00', 200, 184, 1137, 18437, '10.40.26.182'),
  (592, 6, 17, '2026-12-09 03:38:00', 200, 142, 337, 14698, '10.23.196.163'),
  (332, 24, 24, '2026-12-09 03:48:00', 404, 43, 1064, 731, '10.50.253.254'),
  (57, 22, 8, '2026-12-09 03:53:00', 200, 134, 1593, 3104, '10.5.44.207'),
  (309, 18, 15, '2026-12-09 03:54:00', 200, 224, 811, 13733, '10.2.186.144'),
  (90, 6, 17, '2026-12-09 04:03:00', 200, 173, 377, 23278, '10.43.167.194'),
  (441, 28, 8, '2026-12-09 04:08:00', 200, 155, 1386, 14208, '10.14.41.44'),
  (508, 18, 14, '2026-12-09 04:26:00', 200, 156, 2121, 408, '10.10.161.168'),
  (417, 20, 9, '2026-12-09 04:35:00', 200, 195, 575, 9284, '10.21.116.240'),
  (362, 2, 3, '2026-12-09 05:22:00', 200, 48, 597, 25655, '10.6.57.106'),
  (209, 4, 13, '2026-12-09 05:39:00', 200, 205, 396, 14682, '10.13.248.248'),
  (807, 16, 10, '2026-12-09 06:06:00', 200, 92, 1084, 8407, '10.17.13.238'),
  (639, 9, 24, '2026-12-09 06:07:00', 200, 173, 687, 8872, '10.15.146.99'),
  (166, 26, 11, '2026-12-09 06:17:00', 200, 83, 2329, 11685, '10.52.206.138'),
  (86, 17, 30, '2026-12-09 06:21:00', 200, 97, 1984, 18717, '10.39.246.24'),
  (385, 19, 3, '2026-12-09 07:32:00', 404, 10, 419, 152, '10.53.126.10'),
  (615, 13, 35, '2026-12-09 07:49:00', 200, 34, 1906, 21128, '10.23.123.85'),
  (211, 10, 28, '2026-12-09 07:50:00', 200, 104, 1683, 1558, '10.39.208.252'),
  (72, 1, 4, '2026-12-09 07:59:00', 200, 211, 2089, 6912, '10.24.140.132'),
  (529, 15, 7, '2026-12-09 08:33:00', 200, 197, 883, 5730, '10.44.181.111'),
  (754, 9, 24, '2026-12-09 08:58:00', 200, 185, 335, 6541, '10.25.139.155'),
  (386, 9, 24, '2026-12-09 09:28:00', 200, 74, 1530, 5344, '10.40.228.88'),
  (725, 11, 34, '2026-12-09 10:14:00', 200, 68, 1080, 17257, '10.28.143.214'),
  (591, 24, 24, '2026-12-09 10:45:00', 200, 145, 1162, 15276, '10.39.57.30'),
  (842, 1, 1, '2026-12-09 10:56:00', 200, 193, 1486, 1764, '10.22.162.91'),
  (706, 18, 14, '2026-12-09 11:01:00', 200, 64, 874, 1084, '10.57.151.203'),
  (271, 17, 29, '2026-12-09 11:12:00', 200, 213, 1374, 21409, '10.34.97.234'),
  (560, 17, 30, '2026-12-09 11:17:00', 200, 212, 1688, 18857, '10.3.216.25'),
  (236, 13, 35, '2026-12-09 11:21:00', 200, 73, 1367, 10212, '10.29.201.113'),
  (247, 10, 26, '2026-12-09 11:38:00', 200, 84, 299, 18560, '10.46.101.230'),
  (756, 17, 31, '2026-12-09 12:00:00', 200, 70, 2379, 19803, '10.3.178.80'),
  (129, 20, 8, '2026-12-09 12:15:00', 200, 39, 595, 4231, '10.14.203.32'),
  (712, 23, 12, '2026-12-09 13:11:00', 200, 174, 1214, 4483, '10.29.163.107'),
  (729, 17, 30, '2026-12-09 14:12:00', 200, 103, 1084, 7100, '10.42.33.224'),
  (891, 24, 25, '2026-12-09 14:24:00', 200, 75, 1691, 19767, '10.47.58.202'),
  (895, 19, 4, '2026-12-09 14:25:00', 500, 1258, 584, 511, '10.42.6.202'),
  (269, 4, 14, '2026-12-09 14:52:00', 200, 144, 2275, 8711, '10.37.206.198'),
  (250, 11, 33, '2026-12-09 14:54:00', 200, 44, 1633, 16392, '10.23.126.159'),
  (474, 19, 4, '2026-12-09 15:29:00', 200, 89, 1254, 16987, '10.36.62.7'),
  (665, 22, 9, '2026-12-09 15:30:00', 200, 148, 2095, 14175, '10.30.189.226'),
  (583, 15, 7, '2026-12-09 15:58:00', 200, 130, 1745, 19199, '10.24.108.205'),
  (849, 27, 32, '2026-12-09 16:18:00', 200, 90, 2051, 14901, '10.51.164.56'),
  (373, 2, 4, '2026-12-09 16:34:00', 200, 111, 699, 10202, '10.38.242.214'),
  (287, 14, 40, '2026-12-09 16:45:00', 200, 235, 2110, 2844, '10.9.186.178'),
  (356, 11, 34, '2026-12-09 17:05:00', 200, 235, 888, 1844, '10.14.86.203'),
  (820, 19, 3, '2026-12-09 18:03:00', 400, 43, 746, 275, '10.23.220.133'),
  (127, 20, 9, '2026-12-09 19:34:00', 200, 111, 1179, 18724, '10.38.193.92'),
  (794, 27, 34, '2026-12-09 20:26:00', 200, 41, 471, 17929, '10.20.182.211'),
  (20, 1, 1, '2026-12-09 20:38:00', 201, 31, 1601, 21577, '10.23.13.7'),
  (94, 1, 1, '2026-12-09 21:59:00', 200, 154, 1224, 997, '10.3.36.193'),
  (319, 13, 36, '2026-12-09 23:25:00', 200, 41, 673, 16985, '10.53.120.55'),
  (196, 14, 38, '2026-12-09 23:32:00', 200, 219, 2302, 5202, '10.58.162.149'),
  (542, 4, 15, '2026-12-10 00:09:00', 400, 14, 974, 397, '10.1.144.230'),
  (205, 6, 19, '2026-12-10 00:13:00', 200, 182, 2274, 4775, '10.7.206.161'),
  (238, 6, 19, '2026-12-10 00:20:00', 200, 169, 823, 5851, '10.30.45.57'),
  (395, 9, 25, '2026-12-10 00:44:00', 200, 52, 963, 15954, '10.28.169.210'),
  (537, 26, 12, '2026-12-10 01:05:00', 200, 31, 1763, 14474, '10.12.101.64'),
  (651, 20, 9, '2026-12-10 01:08:00', 201, 232, 1293, 24506, '10.28.87.75'),
  (294, 8, 20, '2026-12-10 02:26:00', 200, 83, 316, 17420, '10.38.87.57'),
  (856, 8, 22, '2026-12-10 03:05:00', 201, 112, 1164, 9688, '10.2.194.216'),
  (548, 17, 31, '2026-12-10 03:33:00', 200, 102, 1016, 15959, '10.3.219.124'),
  (637, 6, 17, '2026-12-10 03:40:00', 200, 68, 1236, 21338, '10.49.32.186'),
  (862, 20, 8, '2026-12-10 03:47:00', 200, 107, 2041, 22564, '10.33.149.126'),
  (59, 27, 33, '2026-12-10 04:07:00', 200, 68, 2076, 7614, '10.56.178.195'),
  (265, 11, 34, '2026-12-10 04:10:00', 500, 2493, 427, 866, '10.29.179.98'),
  (678, 5, 10, '2026-12-10 04:42:00', 200, 157, 2077, 8696, '10.49.28.44'),
  (817, 1, 2, '2026-12-10 05:03:00', 200, 57, 850, 23586, '10.16.55.252'),
  (101, 8, 21, '2026-12-10 05:24:00', 200, 223, 612, 14028, '10.26.2.63'),
  (543, 15, 6, '2026-12-10 05:43:00', 200, 150, 2261, 12347, '10.18.254.16'),
  (300, 9, 25, '2026-12-10 06:11:00', 200, 66, 1995, 7334, '10.1.126.115'),
  (563, 24, 24, '2026-12-10 06:27:00', 200, 77, 1100, 18131, '10.41.249.249'),
  (48, 15, 7, '2026-12-10 07:00:00', 200, 181, 886, 3159, '10.20.190.140'),
  (63, 1, 3, '2026-12-10 07:43:00', 200, 191, 2206, 22623, '10.55.107.109'),
  (868, 27, 33, '2026-12-10 08:21:00', 200, 44, 1652, 10569, '10.59.162.137'),
  (741, 24, 23, '2026-12-10 08:30:00', 400, 57, 272, 434, '10.1.169.102'),
  (403, 6, 16, '2026-12-10 08:35:00', 500, 1506, 1255, 861, '10.27.50.60'),
  (758, 8, 22, '2026-12-10 09:02:00', 200, 129, 1127, 21921, '10.51.47.219'),
  (765, 8, 21, '2026-12-10 09:08:00', 200, 105, 1037, 13457, '10.53.229.25'),
  (301, 15, 5, '2026-12-10 09:36:00', 200, 98, 2203, 17497, '10.49.208.14'),
  (325, 19, 2, '2026-12-10 10:48:00', 200, 31, 528, 4970, '10.4.89.100'),
  (423, 5, 12, '2026-12-10 11:15:00', 500, 762, 1923, 650, '10.55.191.156'),
  (796, 2, 4, '2026-12-10 11:21:00', 200, 213, 2140, 21223, '10.32.47.94'),
  (38, 5, 11, '2026-12-10 11:32:00', 200, 23, 2400, 11622, '10.13.28.185'),
  (148, 6, 16, '2026-12-10 12:29:00', 200, 195, 453, 3837, '10.51.36.151'),
  (723, 22, 9, '2026-12-10 12:39:00', 200, 73, 1431, 19926, '10.15.230.43'),
  (506, 4, 13, '2026-12-10 12:40:00', 200, 55, 1387, 20274, '10.55.116.36'),
  (667, 2, 1, '2026-12-10 12:53:00', 200, 151, 1483, 10594, '10.13.252.90'),
  (405, 11, 34, '2026-12-10 12:57:00', 200, 26, 1654, 11033, '10.58.143.141'),
  (7, 20, 9, '2026-12-10 13:21:00', 200, 140, 2281, 17373, '10.52.12.148'),
  (186, 20, 8, '2026-12-10 13:39:00', 404, 56, 497, 227, '10.20.205.62'),
  (341, 23, 11, '2026-12-10 14:50:00', 200, 87, 984, 9796, '10.14.45.208'),
  (733, 22, 9, '2026-12-10 15:19:00', 400, 70, 1488, 223, '10.13.104.95'),
  (136, 22, 8, '2026-12-10 15:53:00', 200, 61, 224, 5041, '10.39.157.67'),
  (645, 15, 5, '2026-12-10 16:08:00', 200, 195, 1207, 2056, '10.8.231.17'),
  (673, 9, 24, '2026-12-10 16:33:00', 200, 62, 358, 21001, '10.41.26.186'),
  (683, 1, 3, '2026-12-10 16:49:00', 200, 193, 1522, 23155, '10.13.210.231'),
  (243, 17, 29, '2026-12-10 17:18:00', 201, 84, 1468, 525, '10.55.36.20'),
  (380, 28, 8, '2026-12-10 17:21:00', 200, 86, 333, 21082, '10.36.59.134'),
  (873, 27, 32, '2026-12-10 17:33:00', 200, 133, 550, 5274, '10.36.124.70'),
  (795, 22, 9, '2026-12-10 18:32:00', 200, 31, 1470, 21981, '10.17.193.96'),
  (189, 18, 13, '2026-12-10 19:18:00', 200, 104, 1619, 6242, '10.53.125.235'),
  (882, 18, 14, '2026-12-10 20:06:00', 200, 110, 2224, 12960, '10.27.128.194'),
  (663, 10, 26, '2026-12-10 20:22:00', 200, 30, 550, 23758, '10.14.69.231'),
  (858, 11, 32, '2026-12-10 20:28:00', 200, 73, 2394, 17310, '10.25.213.225'),
  (488, 11, 32, '2026-12-10 21:03:00', 200, 160, 1432, 25034, '10.45.242.202'),
  (343, 20, 8, '2026-12-10 21:49:00', 404, 14, 245, 387, '10.33.57.15'),
  (472, 1, 4, '2026-12-10 23:02:00', 400, 78, 1254, 246, '10.43.192.90'),
  (394, 14, 38, '2026-12-11 00:13:00', 200, 79, 1926, 19218, '10.43.200.92'),
  (150, 15, 7, '2026-12-11 00:56:00', 200, 31, 1878, 10611, '10.10.136.164'),
  (326, 16, 10, '2026-12-11 01:48:00', 200, 71, 1894, 15038, '10.43.218.101'),
  (689, 4, 13, '2026-12-11 02:07:00', 401, 34, 1688, 412, '10.52.147.32'),
  (635, 24, 25, '2026-12-11 02:11:00', 200, 106, 1488, 2178, '10.25.33.12'),
  (351, 9, 23, '2026-12-11 02:12:00', 200, 236, 245, 1446, '10.6.82.22'),
  (184, 1, 1, '2026-12-11 02:18:00', 200, 68, 818, 16546, '10.13.112.10'),
  (402, 27, 32, '2026-12-11 02:20:00', 200, 20, 748, 15305, '10.32.178.236'),
  (642, 19, 1, '2026-12-11 02:21:00', 200, 168, 1601, 24713, '10.47.213.14'),
  (124, 23, 10, '2026-12-11 02:56:00', 500, 2435, 422, 746, '10.20.18.205'),
  (827, 6, 18, '2026-12-11 03:35:00', 200, 128, 1021, 20024, '10.1.178.180'),
  (15, 17, 29, '2026-12-11 05:25:00', 400, 16, 180, 582, '10.38.42.157'),
  (3, 13, 35, '2026-12-11 05:34:00', 200, 193, 2188, 22662, '10.21.107.102'),
  (361, 28, 9, '2026-12-11 05:59:00', 200, 162, 1808, 4385, '10.40.166.50'),
  (442, 4, 13, '2026-12-11 06:06:00', 200, 141, 902, 14349, '10.12.247.13'),
  (541, 22, 9, '2026-12-11 06:59:00', 200, 168, 2189, 7259, '10.16.42.39'),
  (143, 17, 31, '2026-12-11 07:20:00', 200, 163, 1725, 12139, '10.1.182.99'),
  (292, 26, 10, '2026-12-11 07:27:00', 200, 228, 1756, 11105, '10.56.186.247'),
  (883, 16, 12, '2026-12-11 07:42:00', 200, 80, 668, 10805, '10.31.5.167'),
  (653, 5, 11, '2026-12-11 08:34:00', 200, 201, 756, 3265, '10.35.191.214'),
  (812, 27, 33, '2026-12-11 08:55:00', 404, 73, 727, 860, '10.59.44.107'),
  (93, 26, 12, '2026-12-11 09:33:00', 200, 156, 269, 5416, '10.58.163.35'),
  (13, 13, 36, '2026-12-11 09:56:00', 400, 17, 1975, 825, '10.46.132.116'),
  (695, 6, 17, '2026-12-11 11:16:00', 200, 118, 2067, 13644, '10.24.37.170'),
  (833, 15, 7, '2026-12-11 11:46:00', 200, 206, 911, 23017, '10.1.74.158'),
  (579, 26, 11, '2026-12-11 11:53:00', 200, 128, 298, 7053, '10.39.145.190'),
  (763, 23, 11, '2026-12-11 12:00:00', 200, 50, 651, 9635, '10.31.82.249'),
  (314, 20, 8, '2026-12-11 14:37:00', 200, 199, 1949, 23450, '10.4.96.233'),
  (387, 2, 4, '2026-12-11 15:41:00', 200, 169, 1289, 9412, '10.52.8.93'),
  (242, 20, 8, '2026-12-11 16:26:00', 200, 196, 1835, 7515, '10.19.167.39'),
  (329, 24, 23, '2026-12-11 17:06:00', 200, 229, 2097, 9884, '10.40.192.227'),
  (83, 28, 8, '2026-12-11 17:08:00', 200, 42, 1625, 19602, '10.55.131.85'),
  (158, 23, 12, '2026-12-11 17:10:00', 200, 66, 909, 12184, '10.31.33.233'),
  (471, 22, 8, '2026-12-11 17:12:00', 200, 204, 488, 8491, '10.57.158.41'),
  (540, 13, 35, '2026-12-11 17:28:00', 200, 131, 2125, 6327, '10.33.64.224'),
  (674, 27, 32, '2026-12-11 17:57:00', 200, 88, 340, 8111, '10.46.54.230'),
  (168, 24, 23, '2026-12-11 18:00:00', 200, 186, 2117, 13619, '10.8.182.246'),
  (660, 8, 22, '2026-12-11 18:30:00', 400, 66, 534, 628, '10.29.64.210'),
  (551, 18, 14, '2026-12-11 18:47:00', 200, 198, 2315, 21389, '10.49.160.56'),
  (749, 13, 36, '2026-12-11 19:00:00', 200, 239, 2098, 24705, '10.16.165.251'),
  (191, 24, 24, '2026-12-11 19:09:00', 200, 104, 2223, 20177, '10.47.88.150'),
  (210, 4, 15, '2026-12-11 19:09:00', 200, 183, 687, 5939, '10.49.138.58'),
  (484, 13, 36, '2026-12-11 19:24:00', 200, 238, 752, 21344, '10.32.153.101'),
  (452, 10, 27, '2026-12-11 19:55:00', 200, 146, 1715, 2018, '10.54.42.45'),
  (620, 15, 6, '2026-12-11 20:00:00', 200, 32, 1240, 22805, '10.10.43.154'),
  (824, 16, 11, '2026-12-11 20:31:00', 200, 172, 699, 9572, '10.50.32.109'),
  (734, 15, 5, '2026-12-11 20:56:00', 200, 193, 1379, 1092, '10.31.94.45'),
  (717, 28, 9, '2026-12-11 21:35:00', 200, 180, 1084, 4081, '10.24.229.39'),
  (14, 8, 21, '2026-12-11 21:40:00', 401, 88, 1271, 630, '10.24.49.50'),
  (144, 15, 6, '2026-12-11 22:02:00', 200, 123, 2088, 1842, '10.39.11.222'),
  (323, 10, 27, '2026-12-11 22:08:00', 200, 222, 946, 25430, '10.32.81.96'),
  (281, 16, 11, '2026-12-11 22:26:00', 200, 219, 1433, 16226, '10.5.157.249'),
  (327, 17, 31, '2026-12-11 22:51:00', 200, 114, 2160, 25425, '10.13.36.110'),
  (630, 11, 34, '2026-12-11 23:12:00', 400, 18, 322, 607, '10.9.191.216'),
  (279, 18, 13, '2026-12-11 23:14:00', 201, 89, 1467, 25554, '10.8.140.55'),
  (692, 4, 14, '2026-12-11 23:14:00', 500, 2073, 1137, 319, '10.28.175.188'),
  (544, 26, 11, '2026-12-12 00:24:00', 200, 25, 1614, 15397, '10.26.128.29'),
  (12, 9, 24, '2026-12-12 01:11:00', 200, 214, 2216, 14628, '10.36.17.213'),
  (772, 5, 12, '2026-12-12 01:27:00', 500, 645, 468, 256, '10.37.148.178'),
  (383, 27, 34, '2026-12-12 01:59:00', 200, 110, 585, 15445, '10.37.140.109'),
  (77, 9, 24, '2026-12-12 02:49:00', 200, 191, 1514, 12319, '10.42.200.137'),
  (270, 27, 32, '2026-12-12 03:34:00', 200, 156, 1593, 10770, '10.32.173.106'),
  (791, 10, 27, '2026-12-12 04:04:00', 200, 236, 1867, 10231, '10.17.33.198'),
  (2, 23, 12, '2026-12-12 04:05:00', 200, 168, 1986, 8262, '10.1.41.29'),
  (443, 4, 13, '2026-12-12 04:07:00', 200, 189, 1310, 8677, '10.28.189.27'),
  (857, 17, 29, '2026-12-12 04:18:00', 200, 188, 1129, 6899, '10.7.76.125'),
  (504, 1, 2, '2026-12-12 05:17:00', 200, 157, 1250, 11327, '10.14.43.4'),
  (742, 24, 24, '2026-12-12 05:44:00', 200, 69, 304, 13954, '10.9.39.250'),
  (520, 20, 9, '2026-12-12 06:06:00', 200, 215, 823, 14656, '10.22.155.64'),
  (461, 20, 8, '2026-12-12 06:46:00', 200, 79, 617, 12977, '10.49.48.193'),
  (27, 11, 33, '2026-12-12 07:45:00', 500, 1578, 2095, 301, '10.21.246.114'),
  (671, 10, 26, '2026-12-12 07:45:00', 200, 222, 2083, 6942, '10.52.220.22'),
  (751, 27, 32, '2026-12-12 09:13:00', 200, 116, 538, 9833, '10.11.10.244'),
  (505, 15, 7, '2026-12-12 09:21:00', 200, 67, 1354, 2943, '10.32.23.64'),
  (406, 23, 11, '2026-12-12 10:16:00', 200, 181, 769, 4745, '10.15.198.26'),
  (1, 5, 11, '2026-12-12 10:26:00', 401, 87, 600, 348, '10.58.215.201'),
  (116, 8, 22, '2026-12-12 10:29:00', 400, 66, 643, 189, '10.9.2.157'),
  (84, 1, 2, '2026-12-12 10:50:00', 200, 227, 548, 14255, '10.43.221.52'),
  (526, 8, 20, '2026-12-12 10:51:00', 200, 187, 955, 23562, '10.55.188.90'),
  (227, 14, 39, '2026-12-12 11:09:00', 200, 115, 1629, 3014, '10.27.154.140'),
  (126, 27, 34, '2026-12-12 12:21:00', 200, 107, 1775, 17627, '10.15.6.108'),
  (876, 20, 9, '2026-12-12 12:40:00', 400, 75, 927, 210, '10.60.130.248'),
  (277, 19, 4, '2026-12-12 12:42:00', 404, 48, 1417, 481, '10.31.44.8'),
  (357, 14, 40, '2026-12-12 12:45:00', 200, 80, 739, 15963, '10.7.192.253'),
  (457, 23, 10, '2026-12-12 13:22:00', 200, 43, 1957, 10639, '10.58.158.19'),
  (731, 18, 13, '2026-12-12 13:23:00', 401, 42, 1014, 635, '10.47.47.125'),
  (45, 10, 28, '2026-12-12 13:46:00', 201, 208, 1814, 23575, '10.24.119.144'),
  (50, 22, 8, '2026-12-12 13:51:00', 200, 54, 1774, 11331, '10.36.133.80'),
  (74, 19, 1, '2026-12-12 14:19:00', 404, 81, 1511, 620, '10.21.173.93'),
  (466, 8, 22, '2026-12-12 14:26:00', 200, 82, 1736, 11352, '10.41.121.125'),
  (411, 17, 30, '2026-12-12 15:14:00', 200, 117, 2343, 4387, '10.44.42.36'),
  (676, 15, 7, '2026-12-12 16:20:00', 200, 89, 189, 16702, '10.26.31.80'),
  (104, 28, 9, '2026-12-12 17:31:00', 200, 26, 958, 21713, '10.42.246.13'),
  (446, 14, 39, '2026-12-12 17:31:00', 200, 127, 285, 24461, '10.35.15.167'),
  (233, 8, 21, '2026-12-12 18:03:00', 200, 197, 1733, 24461, '10.52.78.71'),
  (574, 28, 8, '2026-12-12 18:07:00', 201, 176, 260, 2028, '10.23.73.248'),
  (782, 14, 39, '2026-12-12 19:01:00', 200, 120, 835, 15195, '10.59.114.41'),
  (739, 11, 32, '2026-12-12 19:19:00', 200, 46, 1650, 19431, '10.6.247.212'),
  (652, 1, 1, '2026-12-12 19:33:00', 200, 121, 2202, 3321, '10.37.7.5'),
  (164, 11, 33, '2026-12-12 20:26:00', 200, 192, 1549, 18114, '10.48.112.11'),
  (889, 5, 10, '2026-12-12 20:50:00', 200, 110, 467, 13042, '10.54.16.246'),
  (680, 9, 25, '2026-12-12 20:58:00', 200, 228, 690, 1290, '10.14.151.124'),
  (483, 13, 35, '2026-12-12 20:59:00', 200, 121, 879, 3887, '10.43.160.204'),
  (427, 9, 24, '2026-12-12 21:24:00', 200, 54, 2071, 17511, '10.21.102.141'),
  (818, 17, 30, '2026-12-12 22:05:00', 200, 182, 1103, 23906, '10.51.55.242'),
  (677, 2, 1, '2026-12-12 22:12:00', 200, 76, 1086, 13468, '10.56.225.58'),
  (28, 5, 12, '2026-12-12 22:33:00', 200, 226, 567, 7423, '10.15.2.245'),
  (789, 26, 12, '2026-12-13 00:00:00', 200, 154, 504, 11360, '10.3.15.93'),
  (481, 4, 15, '2026-12-13 00:02:00', 200, 172, 1444, 3135, '10.21.178.201'),
  (705, 8, 21, '2026-12-13 00:21:00', 404, 23, 298, 464, '10.45.62.153'),
  (390, 22, 8, '2026-12-13 00:31:00', 200, 238, 1946, 21005, '10.48.31.61'),
  (98, 16, 11, '2026-12-13 01:24:00', 200, 73, 1755, 24328, '10.3.238.201'),
  (434, 26, 12, '2026-12-13 01:41:00', 200, 27, 1143, 21857, '10.51.198.68'),
  (636, 22, 8, '2026-12-13 01:59:00', 200, 41, 2363, 21573, '10.32.69.203'),
  (761, 17, 31, '2026-12-13 02:59:00', 200, 86, 1096, 13813, '10.14.226.211'),
  (26, 11, 33, '2026-12-13 03:05:00', 200, 38, 1749, 10391, '10.12.176.45'),
  (245, 15, 7, '2026-12-13 03:10:00', 200, 207, 368, 1316, '10.30.137.183'),
  (349, 17, 29, '2026-12-13 03:23:00', 200, 231, 885, 1593, '10.45.136.90'),
  (320, 5, 11, '2026-12-13 04:30:00', 200, 31, 1486, 10579, '10.1.158.148'),
  (699, 2, 3, '2026-12-13 04:43:00', 200, 219, 657, 17602, '10.15.188.7'),
  (649, 24, 25, '2026-12-13 06:11:00', 200, 140, 844, 6533, '10.1.100.103'),
  (78, 24, 25, '2026-12-13 06:25:00', 200, 173, 807, 24279, '10.10.67.205'),
  (525, 15, 5, '2026-12-13 06:57:00', 200, 107, 287, 17585, '10.20.241.201'),
  (145, 28, 9, '2026-12-13 07:07:00', 404, 11, 655, 458, '10.28.133.99'),
  (835, 13, 35, '2026-12-13 07:33:00', 200, 63, 1394, 20074, '10.1.120.253'),
  (844, 17, 31, '2026-12-13 08:08:00', 200, 58, 1568, 12878, '10.38.185.39'),
  (202, 26, 10, '2026-12-13 08:14:00', 500, 2242, 224, 425, '10.8.160.31'),
  (82, 20, 9, '2026-12-13 08:24:00', 200, 192, 1846, 5479, '10.58.166.38'),
  (173, 9, 25, '2026-12-13 08:52:00', 200, 164, 2185, 8978, '10.50.162.251'),
  (519, 22, 8, '2026-12-13 09:04:00', 200, 197, 1981, 6381, '10.41.177.233'),
  (838, 17, 30, '2026-12-13 09:21:00', 200, 73, 975, 10702, '10.29.46.157'),
  (369, 11, 33, '2026-12-13 10:01:00', 200, 222, 702, 1512, '10.56.149.218'),
  (456, 23, 10, '2026-12-13 10:04:00', 200, 82, 1183, 7393, '10.35.121.154'),
  (885, 2, 2, '2026-12-13 10:26:00', 200, 88, 292, 20394, '10.35.196.131'),
  (106, 11, 32, '2026-12-13 10:28:00', 200, 180, 2296, 19527, '10.35.121.127'),
  (339, 27, 32, '2026-12-13 10:40:00', 200, 178, 1253, 23168, '10.21.65.35'),
  (714, 15, 5, '2026-12-13 10:58:00', 200, 117, 620, 24220, '10.35.6.168'),
  (486, 1, 2, '2026-12-13 11:12:00', 200, 99, 1210, 22636, '10.35.122.174'),
  (316, 17, 31, '2026-12-13 11:18:00', 200, 130, 1548, 9138, '10.48.235.72'),
  (879, 15, 6, '2026-12-13 11:39:00', 200, 204, 207, 22595, '10.8.86.1'),
  (788, 26, 10, '2026-12-13 11:55:00', 200, 51, 256, 7862, '10.13.86.229'),
  (897, 1, 1, '2026-12-13 12:57:00', 201, 106, 450, 16810, '10.5.235.104'),
  (268, 27, 33, '2026-12-13 14:01:00', 200, 58, 1684, 20889, '10.30.227.137'),
  (262, 9, 25, '2026-12-13 15:18:00', 200, 121, 476, 18016, '10.1.157.190'),
  (594, 4, 14, '2026-12-13 15:25:00', 200, 73, 2169, 11480, '10.28.232.141'),
  (172, 17, 30, '2026-12-13 15:45:00', 200, 40, 1804, 12717, '10.55.188.224'),
  (565, 19, 2, '2026-12-13 15:54:00', 200, 57, 415, 13357, '10.11.19.87'),
  (896, 9, 25, '2026-12-13 16:43:00', 200, 47, 1047, 24686, '10.22.255.201'),
  (182, 15, 6, '2026-12-13 17:04:00', 200, 207, 181, 2677, '10.4.8.251'),
  (490, 20, 8, '2026-12-13 17:22:00', 200, 176, 202, 23296, '10.26.114.174'),
  (297, 14, 39, '2026-12-13 17:29:00', 200, 221, 1259, 9685, '10.32.137.79'),
  (777, 19, 4, '2026-12-13 18:24:00', 400, 19, 205, 224, '10.41.214.98'),
  (62, 14, 38, '2026-12-13 18:32:00', 200, 86, 1382, 19221, '10.30.205.103'),
  (75, 8, 20, '2026-12-13 18:57:00', 201, 62, 1234, 17701, '10.34.196.162'),
  (859, 26, 11, '2026-12-13 19:00:00', 200, 228, 1428, 10332, '10.30.83.167'),
  (228, 2, 4, '2026-12-13 19:03:00', 200, 29, 1199, 19164, '10.28.87.207'),
  (700, 20, 8, '2026-12-13 19:49:00', 200, 142, 387, 4879, '10.27.76.163'),
  (353, 14, 39, '2026-12-13 20:19:00', 200, 230, 1138, 23532, '10.10.67.85'),
  (468, 5, 10, '2026-12-13 20:51:00', 200, 45, 1451, 3704, '10.9.123.40'),
  (613, 17, 31, '2026-12-13 21:13:00', 200, 215, 599, 6832, '10.35.210.147'),
  (371, 2, 1, '2026-12-13 21:17:00', 200, 167, 1772, 10736, '10.10.30.11'),
  (638, 10, 28, '2026-12-13 21:25:00', 200, 128, 1642, 12491, '10.28.153.236'),
  (810, 8, 22, '2026-12-13 21:41:00', 200, 162, 909, 12087, '10.9.237.64'),
  (516, 14, 40, '2026-12-13 21:57:00', 200, 27, 560, 8948, '10.17.155.43'),
  (328, 11, 34, '2026-12-13 21:58:00', 200, 163, 2277, 22468, '10.18.15.159'),
  (69, 13, 35, '2026-12-13 21:59:00', 200, 151, 725, 3940, '10.2.138.241'),
  (524, 20, 9, '2026-12-13 22:32:00', 400, 33, 781, 274, '10.54.214.154'),
  (668, 4, 14, '2026-12-13 22:59:00', 200, 108, 750, 4443, '10.11.211.160'),
  (697, 20, 8, '2026-12-13 23:31:00', 200, 217, 1730, 18851, '10.25.213.104'),
  (523, 15, 5, '2026-12-14 00:03:00', 200, 139, 1287, 15841, '10.12.241.118'),
  (528, 6, 17, '2026-12-14 00:05:00', 500, 2221, 2022, 511, '10.22.207.222'),
  (687, 14, 38, '2026-12-14 00:17:00', 200, 40, 428, 9570, '10.21.229.81'),
  (455, 9, 24, '2026-12-14 00:36:00', 200, 157, 1577, 11131, '10.44.139.114'),
  (878, 26, 10, '2026-12-14 01:23:00', 200, 205, 2127, 23760, '10.2.203.7'),
  (378, 14, 40, '2026-12-14 02:18:00', 200, 212, 410, 9501, '10.24.72.146'),
  (249, 2, 1, '2026-12-14 02:19:00', 200, 230, 1561, 23737, '10.58.146.241'),
  (487, 14, 39, '2026-12-14 02:27:00', 200, 123, 1709, 5256, '10.22.103.45'),
  (165, 15, 7, '2026-12-14 02:28:00', 200, 193, 2181, 23008, '10.28.31.161'),
  (114, 13, 37, '2026-12-14 02:42:00', 200, 163, 915, 10455, '10.48.5.249'),
  (462, 18, 14, '2026-12-14 02:47:00', 200, 211, 1563, 2124, '10.42.220.8'),
  (845, 26, 11, '2026-12-14 02:55:00', 200, 229, 1191, 1014, '10.37.31.10'),
  (464, 13, 36, '2026-12-14 03:09:00', 200, 190, 2165, 3654, '10.35.35.112'),
  (437, 6, 17, '2026-12-14 03:19:00', 200, 70, 469, 16781, '10.54.20.195'),
  (685, 23, 11, '2026-12-14 03:38:00', 200, 140, 1619, 15014, '10.19.17.238'),
  (358, 9, 23, '2026-12-14 04:13:00', 200, 102, 625, 1622, '10.4.86.146'),
  (852, 8, 20, '2026-12-14 04:13:00', 200, 116, 1628, 13709, '10.18.239.105'),
  (886, 2, 2, '2026-12-14 04:40:00', 200, 62, 255, 8736, '10.5.23.235'),
  (229, 8, 20, '2026-12-14 05:09:00', 200, 131, 1858, 19197, '10.22.127.186'),
  (278, 5, 11, '2026-12-14 06:04:00', 201, 63, 1055, 24637, '10.48.97.36'),
  (672, 10, 27, '2026-12-14 06:16:00', 200, 196, 2283, 21657, '10.38.52.113'),
  (17, 1, 3, '2026-12-14 06:25:00', 200, 238, 2195, 23001, '10.47.69.140'),
  (416, 19, 1, '2026-12-14 07:04:00', 200, 119, 2036, 25581, '10.33.115.28'),
  (19, 8, 20, '2026-12-14 08:03:00', 200, 123, 1779, 5267, '10.34.100.97'),
  (500, 20, 9, '2026-12-14 08:19:00', 200, 81, 767, 24636, '10.56.237.17'),
  (311, 10, 26, '2026-12-14 08:59:00', 200, 25, 2010, 15986, '10.3.48.58'),
  (18, 10, 27, '2026-12-14 09:05:00', 200, 171, 2247, 9925, '10.6.213.172'),
  (736, 27, 32, '2026-12-14 09:39:00', 200, 161, 301, 14634, '10.5.238.226'),
  (60, 15, 6, '2026-12-14 10:08:00', 200, 57, 1989, 24747, '10.37.65.111'),
  (92, 2, 1, '2026-12-14 10:19:00', 200, 153, 2033, 18893, '10.7.197.205'),
  (813, 22, 9, '2026-12-14 10:22:00', 200, 71, 1655, 20250, '10.31.184.218'),
  (140, 11, 32, '2026-12-14 10:31:00', 200, 109, 2298, 10524, '10.17.159.29'),
  (370, 1, 3, '2026-12-14 10:37:00', 200, 152, 273, 11680, '10.44.119.87'),
  (204, 8, 21, '2026-12-14 11:02:00', 200, 208, 1970, 24301, '10.13.240.135'),
  (367, 1, 2, '2026-12-14 11:11:00', 201, 95, 1082, 21296, '10.38.157.240'),
  (431, 10, 28, '2026-12-14 11:23:00', 200, 64, 2206, 2200, '10.27.116.69'),
  (847, 17, 31, '2026-12-14 11:56:00', 401, 78, 283, 895, '10.37.146.137'),
  (662, 1, 1, '2026-12-14 12:03:00', 200, 75, 351, 10389, '10.2.239.162'),
  (806, 18, 15, '2026-12-14 13:13:00', 200, 105, 2095, 21592, '10.13.67.17'),
  (872, 20, 9, '2026-12-14 15:01:00', 200, 201, 995, 14150, '10.31.160.169'),
  (194, 23, 12, '2026-12-14 15:09:00', 200, 92, 2182, 1158, '10.43.206.121'),
  (55, 22, 8, '2026-12-14 15:24:00', 200, 50, 615, 11091, '10.32.54.224'),
  (793, 8, 21, '2026-12-14 17:31:00', 200, 27, 397, 7739, '10.53.85.249'),
  (721, 26, 11, '2026-12-14 17:37:00', 200, 224, 325, 15033, '10.6.14.170'),
  (256, 23, 11, '2026-12-14 19:10:00', 200, 205, 1730, 12501, '10.24.181.235'),
  (151, 22, 8, '2026-12-14 19:16:00', 200, 30, 460, 15256, '10.37.211.211'),
  (71, 15, 6, '2026-12-14 19:17:00', 200, 143, 1519, 8595, '10.3.250.35'),
  (299, 26, 10, '2026-12-14 20:26:00', 200, 170, 2392, 3242, '10.30.23.195'),
  (534, 19, 4, '2026-12-14 20:29:00', 200, 160, 544, 24163, '10.47.57.146'),
  (836, 26, 10, '2026-12-14 20:48:00', 400, 32, 1779, 420, '10.53.230.232'),
  (798, 18, 14, '2026-12-14 20:50:00', 200, 64, 214, 23445, '10.26.132.38'),
  (359, 13, 37, '2026-12-14 20:57:00', 200, 90, 1413, 5642, '10.8.142.64'),
  (664, 15, 5, '2026-12-14 21:34:00', 200, 173, 2125, 15263, '10.14.125.171'),
  (244, 13, 36, '2026-12-14 22:10:00', 401, 41, 1862, 153, '10.53.220.246'),
  (428, 5, 10, '2026-12-14 23:28:00', 200, 79, 1286, 15345, '10.26.197.6'),
  (404, 11, 32, '2026-12-14 23:39:00', 200, 165, 1480, 23552, '10.37.195.87'),
  (286, 13, 37, '2026-12-15 00:43:00', 404, 65, 1336, 891, '10.59.149.19'),
  (703, 11, 33, '2026-12-15 00:45:00', 200, 69, 2339, 11744, '10.10.175.135'),
  (460, 11, 32, '2026-12-15 00:52:00', 500, 612, 1872, 498, '10.18.71.107'),
  (296, 17, 29, '2026-12-15 01:00:00', 200, 225, 1987, 12513, '10.21.119.224'),
  (147, 28, 9, '2026-12-15 01:57:00', 200, 44, 2377, 17313, '10.41.27.75'),
  (39, 5, 10, '2026-12-15 02:02:00', 200, 27, 694, 17524, '10.23.154.8'),
  (750, 18, 15, '2026-12-15 02:35:00', 200, 95, 692, 16261, '10.20.164.28'),
  (839, 10, 27, '2026-12-15 03:00:00', 400, 57, 2240, 578, '10.7.111.74'),
  (616, 11, 32, '2026-12-15 03:07:00', 200, 18, 784, 10986, '10.37.67.82'),
  (830, 20, 9, '2026-12-15 03:18:00', 404, 39, 1982, 483, '10.5.244.18'),
  (748, 15, 7, '2026-12-15 04:44:00', 200, 100, 2332, 16985, '10.42.151.90'),
  (35, 18, 15, '2026-12-15 05:43:00', 200, 175, 335, 13644, '10.21.110.153'),
  (183, 28, 8, '2026-12-15 06:02:00', 200, 51, 256, 1089, '10.32.26.197'),
  (43, 14, 38, '2026-12-15 06:18:00', 200, 232, 914, 18520, '10.3.135.88'),
  (235, 9, 23, '2026-12-15 06:59:00', 200, 128, 2123, 14800, '10.29.81.22'),
  (698, 10, 27, '2026-12-15 07:08:00', 200, 216, 1759, 19577, '10.59.16.124'),
  (112, 28, 9, '2026-12-15 07:39:00', 200, 163, 1566, 17187, '10.23.42.191'),
  (489, 16, 12, '2026-12-15 07:54:00', 200, 60, 1326, 19805, '10.5.170.194'),
  (52, 16, 10, '2026-12-15 07:57:00', 200, 173, 2146, 14249, '10.23.87.185'),
  (188, 13, 35, '2026-12-15 07:59:00', 200, 19, 1447, 5861, '10.25.100.194'),
  (694, 18, 13, '2026-12-15 08:38:00', 200, 213, 442, 11246, '10.17.210.253'),
  (200, 13, 35, '2026-12-15 08:47:00', 200, 209, 1384, 4857, '10.26.83.134'),
  (368, 24, 23, '2026-12-15 09:21:00', 400, 80, 193, 620, '10.2.34.211'),
  (702, 13, 37, '2026-12-15 09:51:00', 200, 109, 1711, 1980, '10.39.212.251'),
  (118, 6, 19, '2026-12-15 09:59:00', 200, 131, 677, 3553, '10.15.166.114'),
  (264, 17, 31, '2026-12-15 10:34:00', 200, 76, 608, 9263, '10.13.184.244'),
  (533, 16, 11, '2026-12-15 10:44:00', 200, 30, 521, 17730, '10.23.99.149'),
  (152, 19, 4, '2026-12-15 11:06:00', 200, 218, 183, 9818, '10.50.48.204'),
  (216, 20, 9, '2026-12-15 11:39:00', 200, 76, 1715, 4727, '10.47.58.232'),
  (593, 11, 33, '2026-12-15 11:44:00', 200, 163, 609, 11168, '10.42.200.156'),
  (769, 4, 14, '2026-12-15 12:59:00', 200, 152, 610, 3976, '10.41.149.154'),
  (272, 27, 34, '2026-12-15 13:43:00', 200, 33, 2394, 18298, '10.47.252.129'),
  (737, 9, 25, '2026-12-15 14:01:00', 500, 1039, 891, 556, '10.16.239.157'),
  (88, 8, 20, '2026-12-15 14:07:00', 200, 127, 304, 18320, '10.10.137.74'),
  (254, 10, 26, '2026-12-15 14:57:00', 200, 162, 2001, 18953, '10.21.49.107'),
  (546, 15, 6, '2026-12-15 15:03:00', 200, 47, 1595, 3531, '10.31.163.7'),
  (54, 27, 34, '2026-12-15 15:23:00', 200, 233, 1714, 2484, '10.24.154.56'),
  (482, 9, 25, '2026-12-15 15:40:00', 200, 221, 999, 11425, '10.20.94.112'),
  (65, 14, 40, '2026-12-15 15:54:00', 200, 231, 2129, 16224, '10.22.6.10'),
  (331, 22, 9, '2026-12-15 16:08:00', 200, 158, 303, 16686, '10.52.82.106'),
  (376, 1, 1, '2026-12-15 16:25:00', 200, 194, 1063, 16689, '10.39.50.4'),
  (29, 4, 14, '2026-12-15 16:37:00', 200, 157, 927, 1290, '10.23.80.91'),
  (757, 22, 8, '2026-12-15 16:52:00', 200, 72, 1662, 13554, '10.17.120.250'),
  (142, 14, 39, '2026-12-15 17:19:00', 200, 136, 1721, 22539, '10.7.190.223'),
  (167, 4, 15, '2026-12-15 17:43:00', 201, 219, 265, 14601, '10.30.26.165'),
  (647, 14, 38, '2026-12-15 17:46:00', 200, 239, 1648, 19048, '10.30.31.204'),
  (864, 4, 15, '2026-12-15 20:32:00', 201, 66, 1538, 17021, '10.49.146.224'),
  (379, 28, 8, '2026-12-15 20:34:00', 200, 66, 555, 6822, '10.37.15.2'),
  (429, 11, 32, '2026-12-15 21:42:00', 400, 19, 1237, 644, '10.27.43.252'),
  (622, 18, 13, '2026-12-15 22:01:00', 200, 141, 2133, 12716, '10.56.20.153'),
  (855, 4, 14, '2026-12-15 22:29:00', 200, 23, 1929, 8269, '10.1.221.6'),
  (392, 14, 40, '2026-12-15 22:52:00', 200, 50, 628, 7239, '10.4.191.28'),
  (577, 4, 15, '2026-12-15 22:59:00', 201, 139, 510, 1548, '10.12.124.191'),
  (260, 24, 25, '2026-12-15 23:18:00', 200, 96, 1036, 8465, '10.5.238.157'),
  (778, 1, 1, '2026-12-15 23:36:00', 200, 228, 1833, 21337, '10.5.119.241'),
  (783, 5, 12, '2026-12-15 23:43:00', 200, 214, 831, 5391, '10.43.181.12');
-- строк: 900

-- Проверка: количество оповещений, созданных триггерами
-- SELECT COUNT(*) FROM quota_alerts;


-- #####################################################################
-- #  4/4  ПРЕДСТАВЛЕНИЯ (VIEWS)
-- #####################################################################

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

-- #####################################################################
-- #  ГОТОВО. Проверка: 18 таблиц, 7 представлений, 2 триггера.
-- #####################################################################
