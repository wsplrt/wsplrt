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
