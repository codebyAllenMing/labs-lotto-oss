-- evolve_overfit 的 best_rule（演化出來的規則權重）也是站主專用：權重加上公開的開獎資料就能重算出 next_pick
-- （2026-12-02 驗證時發現）。只補已經有 next_pick 標記、還沒有 best_rule 的列。
UPDATE report.meta m SET private_datasets = m.private_datasets || '["best_rule"]'::jsonb
WHERE m.source = 'strategies/evolve_overfit.py'
  AND m.slug || '__best_rule' = ANY(m.datasets)
  AND NOT m.private_datasets ? 'best_rule';
