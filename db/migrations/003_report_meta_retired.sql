-- 報表被同系列的新版本取代、已從 D1（網站）移除的時間。
-- 報表本身仍凍結保留在 Postgres（published_at 不變），需要時可以 lotto publish --force 再推上網站。
ALTER TABLE report.meta ADD COLUMN IF NOT EXISTS retired_at timestamptz;
