-- 模擬選號（Postgres sim schema 的唯讀副本）。lotto sim sync 每次都會先執行這個檔案，不必手動套用。
-- 注意：這個檔案的內容會被當成 SQL 送出，不要在裡面寫問號或分號以外的分隔。
CREATE TABLE IF NOT EXISTS sim_orders (
    id INTEGER PRIMARY KEY, order_no TEXT NOT NULL UNIQUE, game TEXT NOT NULL, as_of_period INTEGER NOT NULL,
    method TEXT NOT NULL, method_name TEXT NOT NULL, source TEXT NOT NULL, note TEXT,
    tickets INTEGER NOT NULL, cost INTEGER NOT NULL, status TEXT NOT NULL,
    target_period INTEGER, prize INTEGER, expected_prize REAL,
    settled_at TEXT, cancelled_at TEXT, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS sim_orders_game_asof ON sim_orders (game, as_of_period);

CREATE TABLE IF NOT EXISTS sim_tickets (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL, game TEXT NOT NULL, as_of_period INTEGER NOT NULL,
    method TEXT NOT NULL, method_name TEXT NOT NULL, ticket_no INTEGER NOT NULL,
    numbers TEXT NOT NULL,
    extra INTEGER,
    note TEXT, created_at TEXT NOT NULL,
    target_period INTEGER, main_hits INTEGER, extra_hit INTEGER, tier INTEGER,
    prize INTEGER, expected_prize REAL, settled_at TEXT
);
CREATE INDEX IF NOT EXISTS sim_game_asof ON sim_tickets (game, as_of_period);
CREATE INDEX IF NOT EXISTS sim_tickets_order ON sim_tickets (order_id);
