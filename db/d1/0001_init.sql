-- Cloudflare D1（SQLite）：網站唯讀副本。由家裡主機的 pipeline 寫入（lotto sync / lotto publish）。
-- 只用 TEXT / INTEGER / REAL；JSON 一律存成 TEXT。

-- 開獎：update 後由 lotto sync 同步
CREATE TABLE IF NOT EXISTS draws (
    game          TEXT    NOT NULL,      -- super638 / lotto649
    period        INTEGER NOT NULL,
    draw_date     TEXT    NOT NULL,      -- YYYY-MM-DD
    n1 INTEGER NOT NULL, n2 INTEGER NOT NULL, n3 INTEGER NOT NULL,
    n4 INTEGER NOT NULL, n5 INTEGER NOT NULL, n6 INTEGER NOT NULL,   -- 第一區由小到大
    extra         INTEGER NOT NULL,      -- 威力彩第二區 / 大樂透特別號
    appear_order  TEXT    NOT NULL,      -- JSON 陣列，7 個，開出順序
    sell_amount   INTEGER,
    total_amount  INTEGER,
    prizes        TEXT    NOT NULL,      -- JSON：[{tier, name, prize, winner_count, per_prize}]
    PRIMARY KEY (game, period)
);
CREATE INDEX IF NOT EXISTS draws_game_date ON draws (game, draw_date);

-- 報表：lotto publish 寫入，發布後凍結
CREATE TABLE IF NOT EXISTS reports (
    slug          TEXT PRIMARY KEY,
    title         TEXT NOT NULL,
    game          TEXT,                  -- 可空：跨彩種
    description   TEXT,
    kind          TEXT,                  -- backtest / build / manual
    params        TEXT NOT NULL DEFAULT '{}',   -- JSON
    as_of_period  INTEGER,
    charts        TEXT NOT NULL,         -- JSON：[{title, dataset, type?: "table", option?: {ECharts}, height?, heightCompact?}
                                         --        | {type: "section", title}]（段落標題，沒有 dataset）
    published_at  TEXT NOT NULL          -- ISO 8601
);

-- 報表的資料表（每個 dataset 一列）
CREATE TABLE IF NOT EXISTS report_datasets (
    slug     TEXT NOT NULL,
    name     TEXT NOT NULL,              -- 對應 charts[].dataset
    columns  TEXT NOT NULL,              -- JSON：["period", "strategy", ...]
    rows     TEXT NOT NULL,              -- JSON：[[...], [...]]（陣列的陣列，順序同 columns）
    PRIMARY KEY (slug, name)
);

-- 同步狀態（網站顯示最後更新時間）
CREATE TABLE IF NOT EXISTS sync_state (
    key    TEXT PRIMARY KEY,             -- last_sync / last_update_status
    value  TEXT NOT NULL                 -- JSON
);
