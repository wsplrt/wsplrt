# 3. Приведение базы данных к третьей нормальной форме

## 3.1. Исходная («наивная») версия

При первом проектировании каталог и тарифы были описаны одной «широкой» таблицей —
именно так обычно выглядит файл Excel, который приносят на старте проекта.

```sql
-- УЧЕБНЫЙ ПРИМЕР. Так делать нельзя, таблица в проект не входит.
CREATE TABLE api_catalog_denormalized (
    product_id      INT UNSIGNED  NOT NULL,
    product_code    VARCHAR(32)   NOT NULL,
    product_name    VARCHAR(120)  NOT NULL,
    vendor_id       INT UNSIGNED  NOT NULL,
    vendor_name     VARCHAR(120)  NOT NULL,   -- зависит от vendor_id (транзитивно)
    vendor_country  CHAR(2)       NOT NULL,   -- зависит от vendor_id (транзитивно)
    vendor_status   VARCHAR(32)   NOT NULL,   -- зависит от vendor_id (транзитивно)
    endpoints       VARCHAR(500)  NULL,       -- 'GET /v1/x, POST /v1/y' — список в строке!
    plans           VARCHAR(500)  NULL,       -- 'Free, Business'        — список в строке!
    plan_limits     VARCHAR(500)  NULL,       -- '10000, 500000'         — список в строке!
    PRIMARY KEY (product_id)
);
```

Пример строки:

| product_id | product_code | product_name | vendor_id | vendor_name | vendor_country | vendor_status | endpoints | plans | plan_limits |
|---|---|---|---|---|---|---|---|---|---|
| 1 | NWX-FORECAST | Weather Forecast API | 1 | NordWeather Analytics | FI | active | `GET /v2/forecast, GET /v2/locations` | `Free, Business` | `10000, 500000` |

## 3.2. Первая нормальная форма (1НФ)

**Требование:** все атрибуты атомарны, повторяющихся групп нет.

**Нарушения в исходной таблице:**

- `endpoints`, `plans`, `plan_limits` хранят список значений в одной строке;
- позиции списков связаны только по порядку — нельзя ответить на запрос
  «какой лимит у плана Business», не разбирая строку.

**Исправление:** многозначные атрибуты выносятся в отдельные отношения:

- `endpoints` → таблица `api_endpoints (endpoint_id, product_id, http_method, path)`;
- `plans` → таблица `plans (plan_id, product_id, code, name, monthly_price)`;
- `plan_limits` → таблица `plan_quotas (quota_id, plan_id, metric_id, quota_period, limit_value)`.

Теперь каждая ячейка содержит одно скалярное значение, а у каждой квоты есть
собственный первичный ключ.

## 3.3. Вторая нормальная форма (2НФ)

**Требование:** атрибут зависит от **всего** составного первичного ключа, а не от его части.

В модели есть две таблицы с составными ключами — проверим их:

| Таблица | Составной ключ | Неключевые атрибуты | Зависят от всего ключа? |
|---|---|---|---|
| `vendor_managers` | (`vendor_id`, `user_id`) | `appointed_at`, `is_primary` | да — дата назначается именно паре «вендор + менеджер» |
| `plan_quotas` | уникальный (`plan_id`, `metric_id`, `quota_period`) | `limit_value`, `overage_price` | да — лимит задаётся только вместе с планом, метрикой и периодом |

**Пример нарушения 2НФ (гипотетический):** если бы в `plan_quotas` хранили
`plan_name` или `monthly_price`, они зависели бы только от `plan_id` — части ключа.
В итоговой модели таких атрибутов нет: название и цена плана живут в `plans`.
Аналогично в `subscriptions` нет `app_name` и `plan_price` — они берутся из
`consumer_apps` и `plans` соединением.

## 3.4. Третья нормальная форма (3НФ)

**Требование:** нет транзитивных зависимостей — неключевой атрибут не зависит от другого
неключевого атрибута.

### Пример 1. Данные вендора внутри продукта

**Было:**

```
api_products(product_id, code, name, vendor_id,
             vendor_name, vendor_country, vendor_status)   ← транзитивно от vendor_id
```

**Аномалии:**

- *обновление*: переименование вендора требует правки всех его продуктов;
- *вставка*: нельзя завести вендора без продукта;
- *удаление*: удалив последний продукт, теряем данные вендора.

**Стало:**

```
vendors(vendor_id, code, name, country_code, contact_email, current_status_id)
api_products(product_id, vendor_id, code, name, version, category, ...)
```

`vendor_name`, `vendor_country` устранены; статус хранится один раз —
через `current_status_id` со справочником `vendor_statuses`.

### Пример 2. Лимит квоты внутри факта потребления

**Было:** таблица факта хранила и лимит, и израсходованное значение:

```
quota_usage(subscription_id, plan_id, plan_name, metric_code,
            monthly_limit, used_value)   ← monthly_limit зависит от плана, не от факта
```

**Стало:**

```
plan_quotas(quota_id, plan_id, metric_id, quota_period, limit_value, overage_price)
quota_usage(usage_id, subscription_id, quota_id, period_start, used_value)
```

Теперь изменение лимита — это один `UPDATE plan_quotas`, а не правка тысяч строк факта.
Именно на этой связи строится представление `v_quota_status` (лимит + расход + процент)
и триггер оповещений.

### Пример 3. Цена и MRR

В `subscriptions` нет `plan_price`: цена плана — атрибут `plans`. Иначе пришлось бы
дублировать цену в каждой подписке и рассинхронизировать её при изменении тарифа.
Выручка (MRR) считается запросом Q15 соединением `subscriptions → plans`.

## 3.5. Проверка результата

| Свойство | Как проверено |
|---|---|
| 1НФ | нет колонок со списками; все значения атомарны (ENUM — допустимый скалярный тип) |
| 2НФ | в таблицах с составными ключами нет атрибутов, зависящих от части ключа |
| 3НФ | справочные данные вынесены (`vendor_statuses`, `metrics`, `roles`); в фактах только ключи и измерения |
| Отсутствие дублей | `UNIQUE` на `vendors.code`, `users.email`, `api_keys.key_hash`, `(vendor_id, code, version)`, `(plan_id, metric_id, quota_period)`, `(subscription_id, quota_id, period_start)` |
| Агрегаты не хранятся | количество эндпоинтов, процент квоты, error rate — вычисляются в представлениях |

Проверочный запрос (в БД нет транзитивных дублей названий вендора):

```sql
SELECT p.product_code, v.name AS vendor_name
FROM v_product_catalog p
JOIN v_vendor_directory v ON v.vendor_id = p.vendor_id;
```

## 3.6. Вывод

База приведена к третьей нормальной форме: устранены многозначные атрибуты (1НФ),
зависимости от части составного ключа (2НФ) и транзитивные зависимости
«продукт → вендор», «факт расхода → лимит плана», «подписка → цена плана» (3НФ).
Это исключило аномалии вставки, обновления и удаления, а также обеспечило
единственный источник истины для справочных данных.

> Примечание для защиты. Все таблицы модели находятся в 3НФ; в BCNF они также
> находятся, поскольку единственные детерминанты — первичные и уникальные ключи.
> Дальнейшая денормализация не требуется: объём данных учебного проекта умеренный,
> а представления уже снимают нагрузку с прикладного кода.
