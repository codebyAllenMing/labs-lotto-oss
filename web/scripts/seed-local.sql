-- 本機開發用假資料（只匯入本機模擬 D1，不會上線）。期別用 999xxxxxx，一看就知道是假的。
-- 匯入：npm run db:init:local && npm run db:seed:local
DELETE FROM draws WHERE period >= 999000000;
DELETE FROM report_datasets WHERE slug = 'demo_local_seed';
DELETE FROM reports WHERE slug = 'demo_local_seed';

INSERT INTO draws (game, period, draw_date, n1, n2, n3, n4, n5, n6, extra, appear_order, sell_amount, total_amount, prizes) VALUES
('super638', 999000001, '2026-11-19', 3, 8, 15, 22, 30, 37, 5, '[22,3,37,8,30,15,5]', 61000000, 90000000,
 '[{"tier":1,"name":"頭獎","prize":200000000,"winner_count":0,"per_prize":0},{"tier":10,"name":"普獎","prize":2500000,"winner_count":25000,"per_prize":100}]'),
('super638', 999000002, '2026-11-23', 1, 9, 14, 20, 27, 33, 2, '[9,1,33,14,27,20,2]', 58000000, 88000000,
 '[{"tier":1,"name":"頭獎","prize":210000000,"winner_count":0,"per_prize":0},{"tier":10,"name":"普獎","prize":2400000,"winner_count":24000,"per_prize":100}]'),
('super638', 999000003, '2026-11-26', 1, 14, 18, 21, 31, 35, 1, '[18,21,14,1,35,31,1]', 53800400, 85937607,
 '[{"tier":1,"name":"頭獎","prize":17296010,"winner_count":0,"per_prize":0},{"tier":9,"name":"玖獎","prize":1501600,"winner_count":15016,"per_prize":100},{"tier":10,"name":"普獎","prize":2660900,"winner_count":26609,"per_prize":100}]'),
('lotto649', 999000001, '2026-11-20', 4, 11, 19, 26, 38, 45, 12, '[26,4,45,11,38,19,12]', 98000000, 150000000,
 '[{"tier":1,"name":"頭獎","prize":100000000,"winner_count":0,"per_prize":0},{"tier":8,"name":"普獎","prize":5000000,"winner_count":12500,"per_prize":400}]'),
('lotto649', 999000002, '2026-11-24', 2, 7, 23, 31, 40, 48, 16, '[31,2,48,7,40,23,16]', 101000000, 160000000,
 '[{"tier":1,"name":"頭獎","prize":110000000,"winner_count":0,"per_prize":0},{"tier":8,"name":"普獎","prize":5200000,"winner_count":13000,"per_prize":400}]'),
('lotto649', 999000003, '2026-11-27', 2, 23, 24, 25, 29, 39, 31, '[23,24,29,39,2,25,31]', 106975100, 196480156,
 '[{"tier":1,"name":"頭獎","prize":23659341,"winner_count":0,"per_prize":0},{"tier":2,"name":"貳獎","prize":1875435,"winner_count":2,"per_prize":937717},{"tier":8,"name":"普獎","prize":5400000,"winner_count":13500,"per_prize":400}]');

INSERT INTO reports (slug, title, game, description, kind, params, as_of_period, charts, published_at) VALUES
('demo_local_seed', '【本機假資料】示範報表', 'super638', '本機開發用的假報表，用來測試折線圖與表格的渲染。', 'backtest',
 '{"window":100,"runs":100}', 999000003,
 '[{"title":"總覽","dataset":"overview","type":"table"},{"title":"累積損益（假）","dataset":"pnl","option":{"tooltip":{"trigger":"axis"},"legend":{},"xAxis":{"type":"category"},"yAxis":{"type":"value","name":"元"},"series":[{"name":"策略","type":"line","symbol":"none","encode":{"x":"period","y":"strategy"}},{"name":"隨機中位數","type":"line","symbol":"none","lineStyle":{"type":"dashed"},"encode":{"x":"period","y":"random_median"}}]}},{"title":"各獎項次數（假）","dataset":"tiers","option":{"tooltip":{"trigger":"axis"},"legend":{},"xAxis":{"type":"category"},"yAxis":{"type":"value"},"series":[{"name":"隨機平均","type":"bar","encode":{"x":"name","y":"random_mean"}},{"name":"策略","type":"bar","encode":{"x":"name","y":"strategy"}}]}}]',
 '2026-11-29T03:00:00+08:00');

INSERT INTO report_datasets (slug, name, columns, rows) VALUES
('demo_local_seed', 'overview', '["metric","strategy","random_mean","random_p05","random_p95"]',
 '[["期數",5,5,5,5],["花費（元）",500,500,500,500],["拿回（元）",100,140,0,300],["報酬率（%）",-80,-72,-100,-40]]'),
('demo_local_seed', 'pnl', '["period","strategy","random_median"]',
 '[[999000001,-100,-100],[999000002,-200,-100],[999000003,-200,-200],[999000004,-300,-300],[999000005,-400,-300]]'),
('demo_local_seed', 'tiers', '["name","random_mean","strategy"]',
 '[["捌獎",0.2,0],["玖獎",0.3,1],["普獎",0.5,0]]');

INSERT OR REPLACE INTO sync_state (key, value) VALUES
('last_sync', '{"at":"2026-11-29T03:00:00+08:00","source":"seed-local.sql"}');
