-- Labs-Lotto 初始 schema
-- public：開獎原始資料（pipeline 寫入）
-- report：你做好的結果表 + report.meta（手動發布到 D1）
-- scratch：隨意探索用，pipeline 不會碰

CREATE TABLE games (
    code         text PRIMARY KEY,           -- super638 / lotto649
    name         text NOT NULL,              -- 威力彩 / 大樂透
    main_max     smallint NOT NULL,          -- 第一區號碼上限
    main_pick    smallint NOT NULL,          -- 第一區選幾個
    extra_zone   text NOT NULL CHECK (extra_zone IN ('second', 'special')),
    extra_max    smallint NOT NULL,          -- 第二區上限；大樂透特別號與第一區同池
    draw_dows    smallint[] NOT NULL,        -- 開獎星期（ISO：1=週一）
    first_month  date NOT NULL               -- API 最早有資料的月份
);

INSERT INTO games VALUES
    ('super638', '威力彩', 38, 6, 'second',  8,  '{1,4}', '2008-01-01'),
    ('lotto649', '大樂透', 49, 6, 'special', 49, '{2,5}', '2007-01-01');

-- 一期一列
CREATE TABLE draws (
    game            text NOT NULL REFERENCES games(code),
    period          integer NOT NULL,        -- 例：115000095（前 3 碼民國年，後 6 碼當年序號）
    draw_date       date NOT NULL,
    redeemable_date date,
    numbers         smallint[] NOT NULL,     -- 第一區 6 個，由小到大
    extra           smallint NOT NULL,       -- 威力彩第二區 / 大樂透特別號
    appear_order    smallint[] NOT NULL,     -- 開出順序（7 個，最後一個是 extra）
    sell_amount     bigint,
    total_amount    bigint,
    raw             jsonb NOT NULL,          -- API 原始資料
    fetched_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (game, period),
    CHECK (cardinality(numbers) = 6)
);
CREATE INDEX draws_date_idx ON draws (game, draw_date);

-- 長表：一個號碼一列，方便做頻率、共現、遺漏值
CREATE TABLE draw_numbers (
    game          text NOT NULL,
    period        integer NOT NULL,
    zone          text NOT NULL CHECK (zone IN ('main', 'second', 'special')),
    number        smallint NOT NULL,
    appear_order  smallint NOT NULL,         -- 第幾個開出（1–7）
    PRIMARY KEY (game, period, zone, number),
    FOREIGN KEY (game, period) REFERENCES draws ON DELETE CASCADE
);
CREATE INDEX draw_numbers_number_idx ON draw_numbers (game, zone, number);

-- 各獎項（兩彩種欄位名稱不同，tier 統一成 1=頭獎…）
CREATE TABLE prizes (
    game          text NOT NULL,
    period        integer NOT NULL,
    tier          smallint NOT NULL,
    tier_key      text NOT NULL,             -- API 原始欄位名，例 super638JackpotAssign
    prize         bigint,                    -- 該獎項總獎金
    last_prize    bigint,                    -- 上期累積
    winner_count  integer,
    per_prize     bigint,                    -- 每注獎金
    PRIMARY KEY (game, period, tier),
    FOREIGN KEY (game, period) REFERENCES draws ON DELETE CASCADE
);

-- 每次抓取的紀錄（status 與異常判斷用）
CREATE TABLE fetch_log (
    id          bigserial PRIMARY KEY,
    run_at      timestamptz NOT NULL DEFAULT now(),
    command     text NOT NULL,               -- backfill / update
    game        text NOT NULL,
    month       date NOT NULL,
    ok          boolean NOT NULL,
    rows        integer,
    new_rows    integer,
    message     text
);

CREATE SCHEMA report;

-- 報表設定：一份報表可以引用多張 report.* 結果表、畫多張圖
CREATE TABLE report.meta (
    slug          text PRIMARY KEY,
    title         text NOT NULL,
    game          text REFERENCES games(code),   -- 可空：跨彩種報表
    description   text,
    charts        jsonb NOT NULL DEFAULT '[]',   -- [{title, table, option}]
    created_at    timestamptz NOT NULL DEFAULT now(),
    published_at  timestamptz                    -- 最後一次發布到 D1 的時間；NULL = 未發布
);

CREATE SCHEMA scratch;
