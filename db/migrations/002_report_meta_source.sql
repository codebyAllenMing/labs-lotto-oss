-- 報表來源資訊：哪個策略、什麼參數、截至哪一期、用到哪些結果表
ALTER TABLE report.meta
    ADD COLUMN source       text,               -- 例：strategies/hot_numbers.py；手動建的報表可空
    ADD COLUMN kind         text,               -- backtest / build / manual
    ADD COLUMN params       jsonb NOT NULL DEFAULT '{}',
    ADD COLUMN as_of_period integer,
    ADD COLUMN datasets     text[] NOT NULL DEFAULT '{}';   -- 這份報表用到的 report.* 表名
