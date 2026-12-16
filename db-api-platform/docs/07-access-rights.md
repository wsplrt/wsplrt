# 7. Распределение прав доступа

## 7.1. Принцип

Права выдаются не «людям», а **ролям БД**, а люди получают роль. Это даёт:

- одинаковые права у всех сотрудников одной функции;
- смену прав в одном месте (`GRANT`/`REVOKE` роли);
- принцип минимальных привилегий: аналитик не видит ключи, поддержка не удаляет данные.

| Роль БД | Кто это | Главное ограничение |
|---|---|---|
| `api_admin` | администратор | полный доступ, включая DDL |
| `api_catalog_manager` | менеджер вендоров | не может удалить вендора с продуктами (FK RESTRICT) |
| `api_support` | поддержка | только чтение + точечные `UPDATE` колонок |
| `api_billing` | биллинг | не видит `api_keys` и `request_logs` |
| `api_analyst` | аналитик | только представления `v_*`, базовые таблицы недоступны |
| `api_auditor` | аудитор | чтение журналов, но без IP и объёмов трафика |

## 7.2. Матрица прав

Обозначения: **S** — SELECT, **I** — INSERT, **U** — UPDATE, **D** — DELETE,
**ALL** — полный доступ, «—» — нет прав. `*` — на уровне колонок.

| Объект | api_admin | api_catalog_manager | api_support | api_billing | api_analyst | api_auditor |
|---|---|---|---|---|---|---|
| `vendors` | ALL | S,I,U,D | S | S | — | — |
| `vendor_managers` | ALL | S,I,U,D | S | — | — | — |
| `vendor_status_history` | ALL | S,I,U,D | S | — | — | S |
| `vendor_reviews` | ALL | S,I,U,D | S | — | — | S |
| `vendor_statuses` | ALL | S | S | S | — | — |
| `roles`, `users` | ALL | S | S | — | — | — |
| `api_products` | ALL | S,I,U,D | S | S | — | — |
| `api_endpoints` | ALL | S,I,U,D | S | — | — | — |
| `plans` | ALL | S,I,U,D | S | S + U(price,is_active) | — | — |
| `plan_quotas` | ALL | S,I,U,D | S | S + U(limit,overage) | — | — |
| `metrics` | ALL | S | S | S | — | — |
| `consumer_apps` | ALL | S | S + U(status) | S | — | — |
| `subscriptions` | ALL | S | S + U(status,ends_on) | S | — | S |
| `api_keys` | ALL | S | S + U(is_active,revoked_at,last_used_at,expires_at) | — | — | — |
| `quota_usage` | ALL | S | S | S,I,U | — | — |
| `quota_alerts` | ALL | S | S + U(is_resolved) | S | — | — |
| `request_logs` | ALL | S | S | — | — | S только 6 колонок |
| `v_vendor_directory` | ALL | S | S | S | S | S |
| `v_product_catalog` | ALL | S | S | S | S | — |
| `v_active_subscriptions` | ALL | S | S | S | S | — |
| `v_quota_status` | ALL | S | S | S | S | — |
| `v_quota_breaches` | ALL | S | S | S | S | — |
| `v_endpoint_performance` | ALL | S | S | — | S | — |
| `v_vendor_lifecycle` | ALL | S | S | S | S | S |

## 7.3. Примеры GRANT (MySQL 8.0)

Полный файл: `sql/06_grants_mysql.sql` (для MariaDB — `sql/07_grants_mariadb.sql`).

```sql
-- 1. Роли
CREATE ROLE IF NOT EXISTS
    'api_admin', 'api_catalog_manager', 'api_support',
    'api_billing', 'api_analyst', 'api_auditor';

-- 2. Администратор — всё
GRANT ALL PRIVILEGES ON api_platform.* TO 'api_admin';

-- 3. Менеджер вендоров: чтение всего справочника + запись своей зоны
GRANT SELECT ON api_platform.* TO 'api_catalog_manager';
GRANT INSERT, UPDATE, DELETE ON api_platform.vendors TO 'api_catalog_manager';
GRANT INSERT, UPDATE, DELETE ON api_platform.vendor_status_history TO 'api_catalog_manager';
GRANT INSERT, UPDATE, DELETE ON api_platform.api_products TO 'api_catalog_manager';

-- 4. Поддержка: точечные права на КОЛОНКИ, а не на таблицу целиком
GRANT SELECT ON api_platform.* TO 'api_support';
GRANT UPDATE (is_active, revoked_at, last_used_at, expires_at)
    ON api_platform.api_keys TO 'api_support';
GRANT UPDATE (is_resolved) ON api_platform.quota_alerts TO 'api_support';
GRANT UPDATE (status, ends_on) ON api_platform.subscriptions TO 'api_support';

-- 5. Биллинг: тарифы и квоты, но без ключей и журналов
GRANT SELECT ON api_platform.subscriptions TO 'api_billing';
GRANT SELECT ON api_platform.quota_usage  TO 'api_billing';
GRANT UPDATE (monthly_price, is_active) ON api_platform.plans TO 'api_billing';
GRANT UPDATE (limit_value, overage_price) ON api_platform.plan_quotas TO 'api_billing';

-- 6. Аналитик: только представления (SQL SECURITY DEFINER скрывает базовые таблицы)
GRANT SELECT ON api_platform.v_quota_status TO 'api_analyst';
GRANT SELECT ON api_platform.v_vendor_directory TO 'api_analyst';

-- 7. Аудитор: журнал без персональных данных (колоночные привилегии)
GRANT SELECT (log_id, api_key_id, endpoint_id, requested_at, status_code, latency_ms)
    ON api_platform.request_logs TO 'api_auditor';
```

### Пример отзыва «лишней» привилегии

```sql
GRANT DELETE ON api_platform.api_keys TO 'api_support';   -- выдано по ошибке
REVOKE DELETE ON api_platform.api_keys FROM 'api_support'; -- исправлено
```

### Учётные записи и назначение ролей

```sql
CREATE USER IF NOT EXISTS 'api_analyst'@'localhost' IDENTIFIED BY 'ApiAnalyst#2026';
GRANT 'api_analyst' TO 'api_analyst'@'localhost';
SET DEFAULT ROLE ALL TO 'api_analyst'@'localhost';
```

> В MariaDB последняя строка выглядит иначе: `SET DEFAULT ROLE ALL FOR 'api_analyst'@'localhost';`
> — именно поэтому в проекте два файла прав.

## 7.4. Как проверить права в phpMyAdmin

1. Импортируйте `sql/06_grants_mysql.sql` (нужны права root).
2. Вкладка **«Учётные записи»** (`User accounts`) — видны 6 новых пользователей и роли.
3. Нажмите **«Изменить привилегии»** у `api_analyst` — в списке только `SELECT` на представления.
4. Выйдите из phpMyAdmin и войдите как `api_analyst` (пароль `ApiAnalyst#2026`), выполните:

   ```sql
   SELECT COUNT(*) FROM v_quota_breaches;   -- работает: 40 строк
   SELECT COUNT(*) FROM api_keys;           -- ошибка: доступ запрещён
   ```

5. Войдите как `api_support` и попробуйте удалить вендора:

   ```sql
   DELETE FROM vendors WHERE vendor_id = 1;             -- ошибка: нет прав
   UPDATE api_keys SET is_active = 0 WHERE key_id = 1;  -- работает: колонка разрешена
   UPDATE api_keys SET key_hash = 'x' WHERE key_id = 1; -- ошибка: колонка не разрешена
   ```

6. `SHOW GRANTS FOR 'api_support'@'localhost';` — покажет итоговые права роли.

## 7.5. Почему именно так

- **Представления с `SQL SECURITY DEFINER`** позволяют дать аналитику отчётность,
  не открывая таблицы с ключами и журналами. Это безопаснее, чем `GRANT SELECT` на `*`.
- **Колоночные привилегии** на `api_keys` не дают поддержке подменить хеш ключа,
  но позволяют отозвать ключ (`is_active = 0`) — ровно то, что нужно в инциденте.
- **Аудитор не видит `client_ip`** и объёмы трафика: журнал нужен для проверки фактов
  вызовов, а персональные данные избыточны (минимизация данных).
- **Удаление ограничено внешними ключами**: даже администратор каталога не удалит
  вендора, у которого есть продукты и подписки, — сначала нужно завершить жизненный цикл
  (deprecated → archived).

## 7.6. Вывод

Права распределены между 6 ролями по принципу минимальных привилегий: чтение,
запись и удаление разведены, для чувствительных таблиц использованы колоночные
привилегии, для отчётности — представления. Проверка `SHOW GRANTS` и попытки
запрещённых операций подтверждают, что ограничения работают.
