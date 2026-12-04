-- 隱藏報表：不出現在網站的報表清單、首頁、上一份／下一份、排行榜，只能從隱藏入口（/x/:key）或知道 slug 的人打開。
-- 由策略的 META["hidden"] 決定（lab runner 寫入）；publish 時一併寫到 D1 reports.hidden。
ALTER TABLE report.meta ADD COLUMN IF NOT EXISTS hidden boolean NOT NULL DEFAULT false;
