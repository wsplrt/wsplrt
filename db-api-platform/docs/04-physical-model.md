# 4. Физическая модель, phpMyAdmin «Дизайнер» и целостность

## 4.1. Параметры СУБД

| Параметр | Значение | Обоснование |
|---|---|---|
| СУБД | MySQL 8.0 (совместимо с MariaDB 10.4+) | стандарт для phpMyAdmin, поддержка CHECK, ролей, оконных функций |
| Движок | InnoDB | транзакции, внешние ключи, восстановление после сбоя |
| Кодировка | `utf8mb4` / `utf8mb4_unicode_ci` | ФИО и названия на русском, эмодзи в отзывах |
| Схема | `api_platform` | одна база на платформу |
| Время | `DATETIME`/`DATETIME(3)`, UTC | журнал вызовов требует миллисекунд |

Физическая модель целиком: `diagrams/schema-physical.png`.

![Физическая модель](../diagrams/schema-physical.png)

## 4.2. Выбор типов данных

| Домен | Тип | Почему |
|---|---|---|
| Идентификаторы | `INT UNSIGNED` / `BIGINT UNSIGNED` | без отрицательных значений, запас по диапазону; `BIGINT` — для журналов и фактов |
| Коды и названия | `VARCHAR(32…120)` | ограничение длины как часть контракта данных |
| Справочные перечисления | `ENUM`, `TINYINT UNSIGNED` | компактно и валидируется на уровне БД |
| Деньги | `DECIMAL(10,2)`, `DECIMAL(10,4)` | точная арифметика, без ошибок float |
| Даты и время | `DATE`, `DATETIME`, `DATETIME(3)` | миллисекунды в `request_logs` для SLA |
| Ключи API | `CHAR(64)` для SHA-256, `VARCHAR(12)` для префикса | фиксированная длина хеша |
| Флаги | `TINYINT(1)` | булево значение, совместимо с MySQL/MariaDB |
| Текст описаний | `TEXT` | описания продуктов не ограничены 255 символами |
| IP-адрес | `VARCHAR(45)` | IPv4 и IPv6 |

Ключевое решение безопасности: **секретные части API-ключей не хранятся** — в `api_keys`
лежит только `key_hash` (SHA-256) и публичный `key_prefix` для поиска в логах.

## 4.3. Индексы

| Индекс | Таблица | Зачем |
|---|---|---|
| `PRIMARY KEY` | все 18 | доступ по идентификатору, кластеризация InnoDB |
| `uq_vendors_code`, `uq_users_email`, `uq_api_keys_hash` | справочные уникальные ключи | запрет дублей |
| `uq_products_vendor_code_version` | `api_products` | одна версия продукта у вендора |
| `uq_endpoint_product_method_path` | `api_endpoints` | нет дублирующихся эндпоинтов |
| `uq_plan_quotas (plan_id, metric_id, quota_period)` | `plan_quotas` | одна квота на метрику и период |
| `uq_quota_usage (subscription_id, quota_id, period_start)` | `quota_usage` | идемпотентная запись агрегата |
| `idx_logs_key_time (api_key_id, requested_at)` | `request_logs` | расход по ключу за период |
| `idx_logs_endpoint_time (endpoint_id, requested_at)` | `request_logs` | SLA по эндпоинту |
| `idx_logs_time`, `idx_logs_status` | `request_logs` | отчёты по дням и ошибкам |
| `idx_vsh_vendor (vendor_id, changed_at)` | `vendor_status_history` | последний переход статуса |
| `idx_vendors_status`, `idx_subs_status` | `vendors`, `subscriptions` | фильтры по статусу |

Все внешние ключи автоматически получают индекс (InnoDB создаёт его при необходимости),
дополнительно заданы композитные индексы под реальные запросы Q3, Q6, Q8, Q12.

## 4.4. Ограничения целостности

| Тип | Примеры в проекте |
|---|---|
| `NOT NULL` | все бизнес-обязательные поля (`code`, `name`, `current_status_id`, `requested_at`) |
| `UNIQUE` | см. таблицу индексов |
| `PRIMARY KEY` | суррогатные ключи + составной PK в `vendor_managers` |
| `FOREIGN KEY … ON DELETE RESTRICT` | нельзя удалить вендора с продуктами, план с подписками, ключ с логами |
| `FOREIGN KEY … ON DELETE CASCADE` | удаление вендора чистит историю статусов и менеджеров; удаление подписки — её квоты и ключи |
| `FOREIGN KEY … ON DELETE SET NULL` | `vendor_status_history.changed_by`, `vendor_reviews.reviewer_id` — история остаётся при увольнении сотрудника |
| `CHECK` | `ends_on >= starts_on`, `monthly_price >= 0`, `limit_value > 0`, `status_code BETWEEN 100 AND 599`, `threshold_pct IN (80,100)` |

```sql
-- Пример: даты подписки и статус-код ответа проверяются на уровне БД
CONSTRAINT chk_subs_dates  CHECK (ends_on IS NULL OR ends_on >= starts_on),
CONSTRAINT chk_logs_status CHECK (status_code BETWEEN 100 AND 599)
```

## 4.5. Триггеры управления квотами

Файл `sql/02_triggers.sql`:

| Триггер | Событие | Логика |
|---|---|---|
| `trg_quota_usage_ai` | `AFTER INSERT ON quota_usage` | если расход ≥ 80 % — запись в `quota_alerts` с порогом 80; если ≥ 100 % — с порогом 100 |
| `trg_quota_usage_au` | `AFTER UPDATE ON quota_usage` | то же при росте потребления |

Триггеры записаны одиночным оператором `INSERT … SELECT` без `BEGIN … END`,
поэтому **не требуют `DELIMITER`** и импортируются в любую версию phpMyAdmin.
`INSERT IGNORE` вместе с `UNIQUE (subscription_id, quota_id, period_start, threshold_pct)`
гарантирует, что оповещение создаётся один раз на порог.

```sql
CREATE TRIGGER trg_quota_usage_ai
AFTER INSERT ON quota_usage
FOR EACH ROW
INSERT IGNORE INTO quota_alerts
    (subscription_id, quota_id, period_start, threshold_pct, usage_value)
SELECT NEW.subscription_id, pq.quota_id, NEW.period_start,
       CASE WHEN NEW.used_value >= pq.limit_value THEN 100 ELSE 80 END,
       NEW.used_value
FROM plan_quotas pq
WHERE pq.quota_id = NEW.quota_id
  AND pq.limit_value > 0
  AND NEW.used_value >= pq.limit_value * 0.8;
```

## 4.6. Проверка структуры и связей в «Дизайнере» phpMyAdmin

1. Импортируйте `sql/99_all_in_one.sql` (создаёт базу `api_platform`).
2. В левом дереве выберите базу `api_platform`.
3. Откройте вкладку **«Дизайнер»** (`Designer`). Если вкладки нет — включите её в
   настройках phpMyAdmin (`$cfg['Servers'][$i]['Designer']`), в XAMPP она доступна сразу.
4. Нажмите **«Развернуть БД»** / `Expand DB`, затем **«Сохранить расположение»**.
5. Проверьте глазами:
   - 18 таблиц, между ними 23 линии связей (в физической модели 24 FK, две связи идут
     из `vendor_status_history` в `vendor_statuses` — «из» и «в»);
   - линии идут от `vendors` к `api_products`, от `api_products` к `plans`,
     от `plans` к `plan_quotas`, от `subscriptions` к `api_keys`;
   - у связей подписи `1:N`.
6. Нажмите на любую связь — phpMyAdmin покажет `ON DELETE`/`ON UPDATE`, их можно
   отредактировать через **«Связи»** (`Relations view`).

**Скриншот для слайда 7:** увеличьте масштаб до 100 %, уберите панель запросов,
сделайте снимок области схемы. На скриншоте должны быть видны имена таблиц и линии связей.

## 4.7. Объём демонстрационных данных

| Таблица | Строк | Таблица | Строк |
|---|---:|---|---:|
| `roles` | 6 | `consumer_apps` | 12 |
| `vendor_statuses` | 6 | `subscriptions` | 26 |
| `metrics` | 4 | `api_keys` | 28 |
| `users` | 10 | `quota_usage` | 126 |
| `vendors` | 9 | `quota_alerts` | 75 (созданы триггером) |
| `vendor_managers` | 13 | `request_logs` | 900 |
| `vendor_status_history` | 30 | `vendor_reviews` | 12 |
| `api_products` | 14 | `api_endpoints` | 43 |
| `plans` | 28 | `plan_quotas` | 56 |

Данные генерируются детерминированно (`tools/generate_seed.py`), поэтому результаты
запросов воспроизводимы: цифры в отчёте совпадают с тем, что увидит преподаватель.

## 4.8. Производительность и развитие

- `request_logs` — кандидат на `PARTITION BY RANGE (TO_DAYS(requested_at))` по месяцам:
  старые партиции можно отсоединять и архивировать, не блокируя запись.
- Агрегат `quota_usage` обновляется сервисом метрик (или задачей ETL); в проекте
  предусмотрен запрос сверки Q14 «агрегат ↔ журнал».
- Для очень больших объёмов возможен перенос `request_logs` в колоночное хранилище
  (ClickHouse), а MySQL оставить источником истины по каталогу, подпискам и квотам.

## 4.9. Вывод

Физическая модель реализует ту же логику, что и реляционная: 18 таблиц InnoDB,
23 связи, продуманные типы, индексы под конкретные запросы и ограничения,
которые не дают записать в базу некорректные данные. Логика квот частично
автоматизирована триггерами, а структура проверена в «Дизайнере» phpMyAdmin.
