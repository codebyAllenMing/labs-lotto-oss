-- 006 之前就寫好的 ml_predict／evolve_overfit 報表：補上 private_datasets（只填這份報表實際有的 dataset），
-- 之後重新 publish 時下一期輸出才會標成站主專用。只動 private_datasets 還是 '[]' 的列。
UPDATE report.meta m SET private_datasets = coalesce((
    SELECT jsonb_agg(n ORDER BY n) FROM unnest(ARRAY['next_main','next_main_top','next_second','next_second_top']) n
    WHERE m.slug || '__' || n = ANY(m.datasets)), '[]'::jsonb)
WHERE m.source = 'strategies/ml_predict.py' AND m.private_datasets = '[]'::jsonb;
UPDATE report.meta m SET private_datasets = '["next_pick"]'::jsonb
WHERE m.source = 'strategies/evolve_overfit.py' AND m.private_datasets = '[]'::jsonb
  AND m.slug || '__next_pick' = ANY(m.datasets);
