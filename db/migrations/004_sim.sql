-- 模擬選號（sim）：沒有真的購買彩券，只用來測試各方法的結果。
-- 每次開獎前，各方法的測試組合寫進來並凍結；開獎後用實際號碼與實際獎金對獎。
-- 一批組合 = 一張注單（sim."order"）：自動產生的每個方法一張（5 注），lotto sim add 每次一張。
CREATE SCHEMA IF NOT EXISTS sim;

CREATE TABLE IF NOT EXISTS sim."order" (
    id             bigserial PRIMARY KEY,
    order_no       text NOT NULL UNIQUE,          -- {S|L}{as_of_period}-{方法大寫|U<n>}，例 S115000095-GBM、L115000140-U1
    game           text NOT NULL,                 -- super638 / lotto649
    as_of_period   integer NOT NULL,              -- 產生時已知的最新一期
    method         text NOT NULL,                 -- gbm / logreg / decay / hot / random / user
    method_name    text NOT NULL,
    source         text NOT NULL CHECK (source IN ('auto', 'user')),
    note           text,
    tickets        smallint NOT NULL,             -- 注數
    cost           integer NOT NULL,              -- 注數 × 每注價格
    status         text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'settled', 'cancelled')),
    target_period  integer,                       -- 對獎的期別（as_of 之後的第一期）
    prize          bigint,                        -- 各注獎金加總
    expected_prize double precision,              -- 各注理論期望獎金加總
    settled_at     timestamptz,
    cancelled_at   timestamptz,                   -- 截止前取消（只限自己挑的注單；資料保留）
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS sim_order_game_asof ON sim."order" (game, as_of_period);

CREATE TABLE IF NOT EXISTS sim.ticket (
    id             bigserial PRIMARY KEY,
    order_id       bigint NOT NULL REFERENCES sim."order"(id),
    game           text NOT NULL,
    as_of_period   integer NOT NULL,
    method         text NOT NULL,
    method_name    text NOT NULL,
    ticket_no      smallint NOT NULL,             -- 注單裡的第幾注（1..n）
    numbers        smallint[] NOT NULL,           -- 6 個不重複號碼，由小到大
    extra          smallint,                      -- 威力彩第二區 1..8（必填）；大樂透 NULL
    note           text,
    created_at     timestamptz NOT NULL DEFAULT now(),
    -- 對獎（開獎前為 NULL）
    target_period  integer,
    main_hits      smallint,
    extra_hit      boolean,                       -- 威力彩：第二區中了；大樂透：特別號在選的 6 個裡
    tier           smallint,                      -- 0 = 沒中
    prize          bigint,                        -- 元；規則同 lab/data.load_prizes
    expected_prize double precision,              -- 該期每注的理論期望獎金
    settled_at     timestamptz,
    UNIQUE (order_id, ticket_no),
    CHECK (cardinality(numbers) = 6)
);
CREATE INDEX IF NOT EXISTS sim_ticket_game_asof ON sim.ticket (game, as_of_period);

-- 組合產生後不能改：numbers / extra 一律擋下（只有對獎欄位會被填）
CREATE OR REPLACE FUNCTION sim.ticket_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.numbers IS DISTINCT FROM OLD.numbers OR NEW.extra IS DISTINCT FROM OLD.extra THEN
        RAISE EXCEPTION 'sim.ticket % 的組合已凍結，不能修改', OLD.id;
    END IF;
    RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER ticket_immutable BEFORE UPDATE ON sim.ticket
    FOR EACH ROW EXECUTE FUNCTION sim.ticket_immutable();
