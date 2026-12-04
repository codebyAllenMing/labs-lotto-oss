-- 站主專用的 dataset（例如對下一期的輸出）：公開 API 不回傳，只有 /api/private/* 看得到。
-- 由策略的 META["private_datasets"] 決定（lab runner 寫入，只記這份報表實際有的 dataset 名稱，不含 slug 前綴）；
-- publish 時寫到 D1 report_datasets.private（db/d1/0004_private.sql）。
ALTER TABLE report.meta ADD COLUMN IF NOT EXISTS private_datasets jsonb NOT NULL DEFAULT '[]'::jsonb;
