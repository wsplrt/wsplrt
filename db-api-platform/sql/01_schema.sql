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
