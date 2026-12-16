# 2. ER-диаграмма и переход к реляционной модели

## 2.1. ER-диаграмма

![ER-диаграмма: сущности и связи](../diagrams/er-conceptual.png)

Полноразмерная версия: `diagrams/er-conceptual.png`, интерактивная версия для GitHub —
`diagrams/er.mmd` (Mermaid).

**Ключевые сущности и связи.** Центр модели — вендор: он владеет API-продуктами,
а продукты имеют тарифные планы и квоты. Потребители (приложения) подписываются на
планы; подписка порождает ключи, расход квот и журналы вызовов.

| Связь | Тип | Реализация |
|---|---|---|
| users — roles | 1:N | `users.role_id → roles.role_id` |
| vendors — users (через менеджеров) | **M:N** | промежуточная `vendor_managers (vendor_id, user_id)` |
| vendor_statuses — vendors | 1:N | `vendors.current_status_id → vendor_statuses.status_id` |
| vendors — vendor_status_history | 1:N | `vendor_status_history.vendor_id` |
| vendors — vendor_reviews | 1:N | `vendor_reviews.vendor_id` |
| vendors — api_products | 1:N | `api_products.vendor_id` |
| api_products — api_endpoints | 1:N | `api_endpoints.product_id` |
| api_products — plans | 1:N | `plans.product_id` |
| plans — plan_quotas | 1:N | `plan_quotas.plan_id` |
| metrics — plan_quotas | 1:N | `plan_quotas.metric_id` |
| consumer_apps — plans (подписка) | **M:N** | промежуточная `subscriptions (app_id, plan_id, status, starts_on, ends_on)` |
| subscriptions — api_keys | 1:N | `api_keys.subscription_id` |
| subscriptions — quota_usage | 1:N | `quota_usage.subscription_id` |
| plan_quotas — quota_usage | 1:N | `quota_usage.quota_id` |
| subscriptions — quota_alerts | 1:N | `quota_alerts.subscription_id` |
| plan_quotas — quota_alerts | 1:N | `quota_alerts.quota_id` |
| api_keys — request_logs | 1:N | `request_logs.api_key_id` |
| api_endpoints — request_logs | 1:N | `request_logs.endpoint_id` |

Связей 1:1 в модели нет: все «одиночные» сущности (профиль вендора, конфигурация тарифа)
поглощены соответствующими таблицами, чтобы не плодить лишние соединения.

## 2.2. Правила преобразования ER → реляционная модель

1. **Сущность → таблица.** Каждая сущность становится таблицей, атрибуты — колонками.
2. **Простой атрибут → колонка** с типом, соответствующим домену. Уникальные бизнес-идентификаторы
   (`vendors.code`, `users.email`, `api_keys.key_hash`) получают `UNIQUE`.
3. **Составной атрибут → несколько колонок** (например, адрес/контакты разложены на
   `contact_email`, `website`, `country_code`).
4. **Многозначный атрибут → отдельная таблица.** Пример: у плана несколько квот —
   это не «строка с перечислением через запятую», а `plan_quotas` (по строке на метрику).
5. **Связь 1:N → внешний ключ на стороне «многие»** с индексом и правилом
   `ON DELETE RESTRICT` (запрет удалять вендора с продуктами) или `CASCADE` для
   подчинённых журналов.
6. **Связь M:N → промежуточная таблица** с составным первичным ключом и атрибутами связи:
   - `vendor_managers (vendor_id, user_id)` + `appointed_at`, `is_primary`;
   - `subscriptions (subscription_id, app_id, plan_id)` + `status`, `starts_on`, `ends_on` —
     здесь атрибуты связи (срок, статус) важнее самого факта связи.
7. **Многозначный атрибут-справочник → отдельная таблица-справочник** с `UNIQUE(code)`.

## 2.3. Реляционная модель (18 отношений)

Обозначения: **PK** — первичный ключ, *FK* — внешний ключ, U — уникальный индекс.

| Таблица | Назначение | Ключи и основные атрибуты |
|---|---|---|
| `roles` | роли сотрудников | **PK** `role_id`; U `code`; `name`, `description`, `is_internal` |
| `vendor_statuses` | статусы жизненного цикла | **PK** `status_id`; U `code`; `name`, `is_terminal`, `sort_order` |
| `metrics` | метрики квот | **PK** `metric_id`; U `code`; `name`, `unit` |
| `users` | сотрудники платформы | **PK** `user_id`; U `email`; *FK* `role_id`; `full_name`, `password_hash`, `is_active` |
| `vendors` | вендоры | **PK** `vendor_id`; U `code`, U `contact_email`; *FK* `current_status_id`; `name`, `legal_name`, `country_code`, `onboarded_at` |
| `vendor_managers` | M:N вендоры ↔ менеджеры | **PK** (`vendor_id`, `user_id`); *FK* оба; `appointed_at`, `is_primary` |
| `vendor_status_history` | история статусов | **PK** `history_id`; *FK* `vendor_id`, `from_status_id`, `to_status_id`, `changed_by`; `changed_at`, `reason` |
| `vendor_reviews` | аккредитации | **PK** `review_id`; *FK* `vendor_id`, `reviewer_id`; `decision`, `comments`, `reviewed_at` |
| `api_products` | API-продукты | **PK** `product_id`; U (`vendor_id`, `code`, `version`); *FK* `vendor_id`; `name`, `category`, `is_public`, `published_at`, `retired_at` |
| `api_endpoints` | эндпоинты | **PK** `endpoint_id`; U (`product_id`, `http_method`, `path`); *FK* `product_id`; `summary`, `is_deprecated` |
| `plans` | тарифные планы | **PK** `plan_id`; U (`product_id`, `code`); *FK* `product_id`; `name`, `monthly_price`, `currency`, `rate_limit_per_sec` |
| `plan_quotas` | квоты плана | **PK** `quota_id`; U (`plan_id`, `metric_id`, `quota_period`); *FK* `plan_id`, `metric_id`; `limit_value`, `overage_price` |
| `consumer_apps` | приложения-потребители | **PK** `app_id`; `name`, `owner_email`, `company`, `status` |
| `subscriptions` | подписка приложения на план | **PK** `subscription_id`; *FK* `app_id`, `plan_id`; `status`, `starts_on`, `ends_on` |
| `api_keys` | API-ключи | **PK** `key_id`; U `key_hash`; *FK* `subscription_id`; `key_prefix`, `is_active`, `expires_at`, `revoked_at` |
| `quota_usage` | расход квот | **PK** `usage_id`; U (`subscription_id`, `quota_id`, `period_start`); *FK* `subscription_id`, `quota_id`; `used_value` |
| `quota_alerts` | оповещения о порогах | **PK** `alert_id`; U (`subscription_id`, `quota_id`, `period_start`, `threshold_pct`); *FK* `subscription_id`, `quota_id`; `usage_value`, `is_resolved` |
| `request_logs` | журнал вызовов | **PK** `log_id`; *FK* `api_key_id`, `endpoint_id`; `requested_at`, `status_code`, `latency_ms`, `request_bytes`, `response_bytes`, `client_ip` |

## 2.4. Примеры преобразования M:N

**Было (концептуально):**

```
consumer_apps  ──< подписка >──  plans
vendors        ──< менеджеры >── users
```

**Стало:**

```sql
CREATE TABLE subscriptions (
    subscription_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    app_id          INT UNSIGNED NOT NULL,
    plan_id         INT UNSIGNED NOT NULL,
    status          ENUM('trial','active','suspended','cancelled','expired') NOT NULL DEFAULT 'trial',
    starts_on       DATE NOT NULL,
    ends_on         DATE NULL,
    PRIMARY KEY (subscription_id),
    CONSTRAINT fk_subs_app  FOREIGN KEY (app_id)  REFERENCES consumer_apps (app_id),
    CONSTRAINT fk_subs_plan FOREIGN KEY (plan_id) REFERENCES plans (plan_id)
);
```

`subscriptions` — не просто «таблица-связка»: у связи есть собственные атрибуты
(статус, даты начала и окончания), и именно она порождает ключи, расход квот и журнал
вызовов. Поэтому у неё суррогатный первичный ключ `subscription_id` и естественный
уникальный индекс `(app_id, plan_id, starts_on)` не вводится — одно приложение может
переподписаться на тот же план позже, сохраняя историю.

## 2.5. Вывод

Все 18 сущностей преобразованы в отношения, атрибуты получили домены и ограничения,
связи 1:N реализованы внешними ключами, связи M:N — промежуточными таблицами.
Полученная модель не содержит вычисляемых «на лету» агрегатов (количество эндпоинтов,
процент расхода квоты) — они рассчитываются запросами и представлениями, а не хранятся
в таблицах.
