-- 站主專用的 dataset（對應 Postgres report.meta.private_datasets）：1 = 公開的 GET /api/reports/:slug 不回傳，
-- 只有 /api/private/reports/:slug 看得到。新發布的報表由 publish 逐一寫入；下面的 UPDATE 補標已經在 D1 的舊報表。
-- lotto publish 發現 report_datasets 沒有這個欄位時會自動執行整個檔案，遠端不用手動套用。
ALTER TABLE report_datasets ADD COLUMN private INTEGER NOT NULL DEFAULT 0;
UPDATE report_datasets SET private = 1 WHERE (slug LIKE 'ml\_predict\_%' ESCAPE '\' AND name IN ('next_main','next_main_top','next_second','next_second_top'))
  OR (slug LIKE 'evolve\_overfit\_%' ESCAPE '\' AND name IN ('next_pick','best_rule'));
