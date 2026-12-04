"""模擬選號（sim）：沒有真的購買彩券，只用來測試各方法的結果。開獎為隨機，統計不能預測中獎。

每次開獎前，各方法用「截至最新一期」的資料產生 5 注測試組合，寫進 sim."order" / sim.ticket 後凍結；
開獎後對照實際號碼與實際獎金對獎（settle）。使用者也可以自己加注單（add），截止前可以取消（remove）。

- 對哪一期：as_of_period = X 的組合，對 X 之後的第一期（期別跨年會跳號，不能用 X + 1）。
- 截止：下一個開獎日（例行星期或 special_draws.toml）20:00（台北）。
- 機率：重用 strategies/ml_predict.py（熱號、近期加權、邏輯迴歸、梯度提升），和該報表的「對下一期的輸出」相同。
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import zlib
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from functools import cache

import numpy as np
import psycopg

from . import ingest
from .config import TZ
from .games import GAMES, Game
from .lab import data
from .lab.rules import theoretical_probs, tier_lookup_array, tier_names

log = logging.getLogger(__name__)

COST = {"super638": 100, "lotto649": 50}
TICKETS_PER_METHOD = 5
MAIN_PICK = 6
CUTOFF_HOUR = 20
MAX_REROLL = 50
PREFIX = {"super638": "S", "lotto649": "L"}
# 固定順序（網站也照這個順序）
METHODS: dict[str, str] = {
    "gbm": "機器學習：梯度提升",
    "logreg": "機器學習：邏輯迴歸",
    "decay": "近期加權（半衰期 20 期）",
    "hot": "熱號（近 50 期）",
    "random": "電腦隨機選號（對照組）",
}
USER_METHOD, USER_NAME = "user", "我自己挑的"
STATUS_TEXT = {"open": "待開獎", "settled": "已對獎", "cancelled": "已取消"}


class SimError(ValueError):
    """使用者可以看懂的錯誤（CLI 直接顯示訊息）。"""


@dataclass(frozen=True)
class Ticket:
    numbers: tuple[int, ...]
    extra: int | None


# ---------- 對哪一期、截止時間 ----------

def _as_of_date(conn, game: str, as_of: int | None) -> tuple[int, date]:
    if as_of is None:
        as_of = data.latest_period(conn, game)
    row = conn.execute("SELECT draw_date FROM draws WHERE game = %s AND period = %s", (game, as_of)).fetchone()
    if not row:
        raise SimError(f"{game} 沒有第 {as_of} 期")
    return as_of, row[0]


def next_draw_date(conn, game: str, as_of: int | None = None) -> date:
    """as_of（預設最新一期）開獎日之後的第一個開獎日（例行星期或 special_draws.toml）。"""
    _, d = _as_of_date(conn, game, as_of)
    g = GAMES[game]
    special = ingest.load_special_dates().get(game, set())
    for i in range(1, 60):
        nd = d + timedelta(days=i)
        if ingest.is_draw_day(g, nd, special):
            return nd
    raise RuntimeError(f"{game}：{d} 之後 60 天內找不到開獎日")


def cutoff(conn, game: str, as_of: int | None = None) -> datetime:
    return datetime.combine(next_draw_date(conn, game, as_of), time(CUTOFF_HOUR), TZ)


def order_no(game: str, as_of: int, suffix: str) -> str:
    return f"{PREFIX[game]}{as_of}-{suffix}"


# ---------- 各方法的機率（strategies/ml_predict.py） ----------

@cache
def _ml():
    from .lab import runner
    return runner.load("ml_predict").module


def method_probs(history, game: Game) -> dict[str, tuple[np.ndarray, np.ndarray | None]]:
    """{方法: (第一區機率 (main_max,), 第二區機率 (extra_max,) 或 None)}，對 t = N（下一期），和 ml_predict 報表的
    next_main / next_second 相同：熱號、近期加權用 simple_probs；機器學習用 t′ < N 全部資料訓練一次。"""
    mp = _ml()
    from threadpoolctl import threadpool_limits
    N = len(history)
    if N <= mp.FEAT_FROM + 1:
        raise SimError(f"{game.code} 只有 {N} 期，機器學習方法至少要 {mp.FEAT_FROM + 2} 期")
    seed = int(mp.PARAMS["seed"])
    t = np.array([N])
    zones = [(mp.indicator(list(history["numbers"]), int(game.main_max)), True)]
    if game.extra_zone == "second":
        zones.append((mp.indicator([int(x) for x in history["extra"]], int(game.extra_max)), False))
    per_zone = []
    with threadpool_limits(1):
        for ind, main in zones:
            p = mp.simple_probs(ind, t, main)
            ml, _ = mp.ml_probs(ind, np.array([], dtype=np.int64), main, N, 1, seed)  # start = N：只做「下一期」那次訓練
            p.update(ml)
            per_zone.append({k: v[-1] for k, v in p.items()})
    return {m: (per_zone[0][m], per_zone[1][m] if len(per_zone) > 1 else None)
            for m in METHODS if m != "random"}


def sim_env_path() -> Path:
    return Path(os.environ.get("LABS_LOTTO_SIM_ENV", Path.home() / ".config/labs-lotto/sim.env"))


def sim_secret() -> str | None:
    """SIM_SECRET（~/.config/labs-lotto/sim.env，chmod 600，不進 git）。

    有設定時，測試組合的亂數種子混入這個密碼：拿到公開的程式碼和開獎資料也重算不出還沒開獎的組合
    （2026-12-02 決定）。沒設定就用舊的種子（公開版／測試）。開獎後的 SHA-256 承諾不受影響。"""
    p = sim_env_path()
    if not p.exists():
        return None
    for line in p.read_text().splitlines():
        k, _, v = line.strip().partition("=")
        if k.strip() == "SIM_SECRET" and v.strip():
            return v.strip().strip('"').strip("'")
    return None


def seed_for(game: str, as_of: int, method: str) -> int:
    msg = f"sim:{game}:{as_of}:{method}".encode()
    secret = sim_secret()
    if not secret:
        return zlib.crc32(msg)
    return int.from_bytes(hmac.new(secret.encode(), msg, hashlib.sha256).digest()[:8], "big")


def make_tickets(game: Game, p: np.ndarray | None, p2: np.ndarray | None, rng: np.random.Generator,
                 n: int = TICKETS_PER_METHOD) -> list[Ticket]:
    """p 為 None = 電腦隨機選號（均勻）。否則第 1 注 = 機率前 6 名（同機率取號碼小的）、第二區取最大（同取小），
    第 2..n 注 = 依 p 加權不放回抽 6 個（第二區依 p2 抽 1 個）；和同方法前面的注重複就重抽，最多 50 次。"""
    second = game.extra_zone == "second"
    K, K2 = int(game.main_max), int(game.extra_max)
    w = None if p is None else p / p.sum()
    w2 = None if (p2 is None or not second) else p2 / p2.sum()
    out: list[Ticket] = []
    if p is not None:
        top = np.argsort(-p, kind="stable")[:MAIN_PICK] + 1
        out.append(Ticket(tuple(sorted(int(x) for x in top)), int(np.argmax(p2)) + 1 if second else None))
    while len(out) < n:
        for _ in range(MAX_REROLL):
            nums = tuple(sorted(int(x) + 1 for x in rng.choice(K, MAIN_PICK, replace=False, p=w)))
            extra = int(rng.choice(K2, p=w2)) + 1 if second else None
            t = Ticket(nums, extra)
            if t not in out:
                break
        out.append(t)
    return out


# ---------- 寫入 ----------

def _insert_order(conn, game: str, as_of: int, no: str, method: str, name: str, source: str,
                  tickets: list[Ticket], note: str | None = None) -> int:
    oid = conn.execute(
        """INSERT INTO sim."order" (order_no, game, as_of_period, method, method_name, source, note, tickets, cost)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (no, game, as_of, method, name, source, note, len(tickets), len(tickets) * COST[game])).fetchone()[0]
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO sim.ticket (order_id, game, as_of_period, method, method_name, ticket_no, numbers, extra, note)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [(oid, game, as_of, method, name, i, list(t.numbers), t.extra, note) for i, t in enumerate(tickets, 1)])
    return oid


def generate(conn: psycopg.Connection, game: str, now: datetime | None = None, as_of: int | None = None) -> int:
    """各方法對下一期各產生一張 5 注的注單；已經有的方法略過。回傳新增的注數。

    as_of 預設最新一期（只用 ≤ as_of 的資料）。截止（as_of 之後下一個開獎日 20:00）之後不產生：
    那時下一期可能已經開出，組合就不算「開獎前寫下」。"""
    g = GAMES[game]
    now = now or datetime.now(TZ)
    as_of, _ = _as_of_date(conn, game, as_of)
    have = {r[0] for r in conn.execute(
        """SELECT method FROM sim."order" WHERE game = %s AND as_of_period = %s AND source = 'auto'""", (game, as_of))}
    todo = [m for m in METHODS if m not in have]
    if not todo:
        return 0
    if now >= cutoff(conn, game, as_of):
        log.warning("%s：已過第 %d 期之後那一期的截止時間（%s），不產生測試組合", g.name, as_of,
                    cutoff(conn, game, as_of).strftime("%Y-%m-%d %H:%M"))
        conn.rollback()
        return 0
    history = data.load_history(conn, game, as_of)
    probs = method_probs(history, g) if any(m != "random" for m in todo) else {}
    inserted = 0
    for m in todo:
        p, p2 = probs.get(m, (None, None))
        tickets = make_tickets(g, p, p2, np.random.default_rng(seed_for(game, as_of, m)))
        _insert_order(conn, game, as_of, order_no(game, as_of, m.upper()), m, METHODS[m], "auto", tickets)
        inserted += len(tickets)
    conn.commit()
    log.info("%s：第 %d 期之後的測試組合，新增 %d 注（%s）", g.name, as_of, inserted, ", ".join(todo))
    return inserted


# ---------- 自己挑的 ----------

def parse_ticket(game: str, text: str) -> Ticket:
    """'03 11 18 22 30 35 + 05'（威力彩要 + 第二區；大樂透不能有 +）。"""
    g = GAMES[game]
    parts = text.split("+")
    if len(parts) > 2:
        raise SimError(f"「{text}」：只能有一個 +")
    if not re.fullmatch(r"[\d\s]*", parts[0]) or (len(parts) == 2 and not re.fullmatch(r"\s*\d+\s*", parts[1])):
        raise SimError(f"「{text}」：只能寫數字、空白和 +")
    nums = [int(x) for x in parts[0].split()]
    if len(nums) != MAIN_PICK or len(set(nums)) != MAIN_PICK:
        raise SimError(f"「{text}」：要 6 個不重複的號碼")
    if not all(1 <= n <= g.main_max for n in nums):
        raise SimError(f"「{text}」：號碼要在 1–{g.main_max}")
    if g.extra_zone == "second":
        if len(parts) != 2:
            raise SimError(f"「{text}」：威力彩要寫第二區，例：03 11 18 22 30 35 + 05")
        extra = int(parts[1])
        if not 1 <= extra <= g.extra_max:
            raise SimError(f"「{text}」：第二區要在 1–{g.extra_max}")
    else:
        if len(parts) == 2:
            raise SimError(f"「{text}」：大樂透只選 6 個號碼，不能寫 +（特別號是開出來的，不用選）")
        extra = None
    return Ticket(tuple(sorted(nums)), extra)


def _check_cutoff(conn, game: str, as_of: int, now: datetime, verb: str) -> None:
    c = cutoff(conn, game, as_of)
    if now >= c:
        raise SimError(f"已過截止時間 {c:%Y-%m-%d %H:%M}（{GAMES[game].name}下一期開獎日 20:00），不能再{verb}")


def add_user(conn: psycopg.Connection, game: str, texts: list[str], note: str | None = None,
             now: datetime | None = None) -> str:
    """一次呼叫 = 一張注單（U1、U2…），回傳單號。"""
    if game not in GAMES:
        raise SimError(f"不認得的彩種：{game}")
    now = now or datetime.now(TZ)
    tickets = [parse_ticket(game, t) for t in texts]
    if not tickets:
        raise SimError("至少要一注")
    as_of = data.latest_period(conn, game)
    _check_cutoff(conn, game, as_of, now, "加注單")
    n = conn.execute("""SELECT count(*) FROM sim."order" WHERE game = %s AND as_of_period = %s AND source = 'user'""",
                     (game, as_of)).fetchone()[0]
    no = order_no(game, as_of, f"U{n + 1}")
    _insert_order(conn, game, as_of, no, USER_METHOD, USER_NAME, "user", tickets, note)
    conn.commit()
    return no


def remove(conn: psycopg.Connection, no: str, now: datetime | None = None) -> None:
    """取消自己挑的注單（截止前）；資料保留、status = cancelled。"""
    now = now or datetime.now(TZ)
    row = conn.execute("""SELECT game, as_of_period, source, status FROM sim."order" WHERE order_no = %s""",
                       (no,)).fetchone()
    if not row:
        raise SimError(f"找不到注單 {no}")
    game, as_of, source, status = row
    if source != "user":
        raise SimError(f"{no} 是方法自動產生的注單，不能取消（只能取消自己挑的）")
    if status != "open":
        raise SimError(f"{no} 狀態是「{STATUS_TEXT[status]}」，不能取消")
    _check_cutoff(conn, game, as_of, now, "取消")
    conn.execute("""UPDATE sim."order" SET status = 'cancelled', cancelled_at = now() WHERE order_no = %s""", (no,))
    conn.commit()


# ---------- 對獎 ----------

def settle(conn: psycopg.Connection, game: str | None = None) -> int:
    """待開獎的注單：as_of 之後已經有開獎就對獎。回傳對獎的注數。"""
    q = """SELECT DISTINCT game, as_of_period FROM sim."order" WHERE status = 'open'"""
    args: list = []
    if game:
        q += " AND game = %s"
        args.append(game)
    batches = conn.execute(q + " ORDER BY game, as_of_period", args).fetchall()
    prize_cache: dict[str, dict] = {}
    total = 0
    for code, as_of in batches:
        target = conn.execute(
            "SELECT period, draw_date, numbers, extra FROM draws WHERE game = %s AND period > %s ORDER BY period LIMIT 1",
            (code, as_of)).fetchone()
        if not target:
            continue
        period, draw_date, numbers, extra = target
        # 期別要接得上：as_of 的下一期，或跨年後新一年的第 1 期（xxx000001）。中間缺期就先不對，避免對錯期
        if period != as_of + 1 and not (period % 1_000_000 == 1 and period // 1_000_000 > as_of // 1_000_000):
            log.warning("%s：注單截至第 %d 期，但下一筆開獎是第 %d 期，中間可能缺資料，先不對獎", GAMES[code].name, as_of, period)
            continue
        if code not in prize_cache:
            prize_cache[code] = data.load_prizes(conn, code)
        prizes = prize_cache[code]
        g = GAMES[code]
        max_tier = max(tier_names(code))
        if not any((period, t) in prizes for t in range(1, max_tier + 1)):
            log.warning("%s 第 %d 期還沒有獎金資料，先不對獎", g.name, period)
            continue
        valid = {t: draw_date >= g.tier_since.get(t, date.min) for t in range(1, max_tier + 1)}  # 同 backtest
        pay = {t: (prizes.get((period, t), 0) if valid[t] else 0) for t in range(1, max_tier + 1)}
        pay[0] = 0
        theo = theoretical_probs(code)
        expected = float(sum(theo[t] * pay[t] for t in range(1, max_tier + 1)))
        lut = tier_lookup_array(code)
        drawn = {int(n) for n in numbers}
        rows = conn.execute(
            """SELECT t.id, t.numbers, t.extra FROM sim.ticket t JOIN sim."order" o ON o.id = t.order_id
               WHERE o.status = 'open' AND o.game = %s AND o.as_of_period = %s""", (code, as_of)).fetchall()
        updates = []
        for tid, nums, ex in rows:
            m = len(drawn & {int(n) for n in nums})
            s = (ex == extra) if g.extra_zone == "second" else (int(extra) in {int(n) for n in nums})
            tier = int(lut[m, int(s)])
            if tier and not valid[tier]:
                tier = 0
            updates.append((period, m, bool(s), tier, pay[tier], expected, tid))
        with conn.cursor() as cur:
            cur.executemany(
                """UPDATE sim.ticket SET target_period = %s, main_hits = %s, extra_hit = %s, tier = %s, prize = %s,
                          expected_prize = %s, settled_at = now() WHERE id = %s""", updates)
        conn.execute(
            """UPDATE sim."order" o SET status = 'settled', target_period = %s, settled_at = now(),
                      prize = s.prize, expected_prize = s.expected
               FROM (SELECT order_id, sum(prize) AS prize, sum(expected_prize) AS expected FROM sim.ticket
                     GROUP BY order_id) s
               WHERE s.order_id = o.id AND o.status = 'open' AND o.game = %s AND o.as_of_period = %s""",
            (period, code, as_of))
        conn.commit()
        total += len(updates)
        log.info("%s：第 %d 期之後的注單對第 %d 期，%d 注", g.name, as_of, period, len(updates))
    return total


# ---------- 查詢 ----------

def list_orders(conn, game: str | None = None, include_all: bool = False, limit: int = 50) -> list[dict]:
    q = """SELECT order_no, game, method, method_name, tickets, cost, status, prize, expected_prize,
                  as_of_period, target_period, note, created_at FROM sim."order" WHERE true"""
    args: list = []
    if game:
        q += " AND game = %s"
        args.append(game)
    if not include_all:
        q += " AND status = 'open'"
    q += " ORDER BY as_of_period DESC, id LIMIT %s"
    args.append(limit)
    cur = conn.execute(q, args)
    return [dict(zip([d.name for d in cur.description], r)) for r in cur.fetchall()]


def show(conn, no: str) -> tuple[dict, list[dict], dict | None]:
    """(注單, 各注, 對獎那一期的開獎 {numbers, extra} 或 None)。"""
    cur = conn.execute("""SELECT * FROM sim."order" WHERE order_no = %s""", (no,))
    row = cur.fetchone()
    if not row:
        raise SimError(f"找不到注單 {no}")
    order = dict(zip([d.name for d in cur.description], row))
    cur = conn.execute("SELECT * FROM sim.ticket WHERE order_id = %s ORDER BY ticket_no", (order["id"],))
    tickets = [dict(zip([d.name for d in cur.description], r)) for r in cur.fetchall()]
    draw = None
    if order["target_period"]:
        d = conn.execute("SELECT numbers, extra FROM draws WHERE game = %s AND period = %s",
                         (order["game"], order["target_period"])).fetchone()
        if d:
            draw = {"numbers": [int(n) for n in d[0]], "extra": int(d[1])}
    return order, tickets, draw


def open_summary(conn) -> dict[str, tuple[int, int, int | None]]:
    """{彩種: (待開獎注數, 待開獎注單數, 最新 as_of)}；還沒 migrate 時回傳空 dict。"""
    if conn.execute("SELECT to_regclass('sim.\"order\"')").fetchone()[0] is None:
        return {}
    out = {}
    for code in GAMES:
        n, orders, as_of = conn.execute(
            """SELECT coalesce(sum(tickets), 0), count(*), max(as_of_period) FROM sim."order"
               WHERE game = %s AND status = 'open'""", (code,)).fetchone()
        out[code] = (int(n), int(orders), as_of)
    return out


def fmt_ticket(numbers, extra, game: str, hit: set[int] | None = None, hit_extra: int | None = None) -> str:
    """'03 11 18 [22] 30 35 + 05'：hit 裡的號碼加中括號。"""
    s = " ".join(f"[{n:02d}]" if hit and n in hit else f"{n:02d}" for n in (int(x) for x in numbers))
    if GAMES[game].extra_zone == "second" and extra is not None:
        e = f"{int(extra):02d}"
        s += f" + {'[' + e + ']' if hit_extra is not None and int(extra) == hit_extra else e}"
    return s
