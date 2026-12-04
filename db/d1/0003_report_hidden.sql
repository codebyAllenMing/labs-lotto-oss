-- 隱藏報表（對應 Postgres report.meta.hidden）：1 = 不出現在 GET /api/reports，只能用 /api/reports/:slug 或 /api/hidden/:strategy 讀。
-- lotto publish 發現 reports 沒有這個欄位時會自動執行這一行，遠端不用手動套用。
ALTER TABLE reports ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0;
