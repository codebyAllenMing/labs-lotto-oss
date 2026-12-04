"""從 Postgres 讀開獎與獎金資料給策略與回測用。"""

from __future__ import annotations

from datetime import date

import pandas as pd
import psycopg

from ..games import GAMES, Game, jackpot_guarantee


def load_history(conn: psycopg.Connection, game: str, as_of: int | None = None) -> pd.DataFrame:
    """回傳舊到新的 DataFrame：period, draw_date, numbers(list[int]), extra。"""
    sql = "SELECT period, draw_date, numbers, extra FROM draws WHERE game = %s"
    args: list = [game]
    if as_of is not None:
        sql += " AND period <= %s"
        args.append(as_of)
    rows = conn.execute(sql + " ORDER BY period", args).fetchall()
    df = pd.DataFrame(rows, columns=["period", "draw_date", "numbers", "extra"])
    df["numbers"] = df["numbers"].map(lambda a: [int(x) for x in a])
    return df


def prize_value(game: Game, tier: int, draw_date: date, prize: int, last_prize: int, winners: int, per_prize: int,
                prev_pool: int | None = None) -> int:
    """假如這一期「多一注」中了這個獎（也就是我們），這一注可以拿多少（元）。

    欄位意思（docs/rules.md §1）：prize = 本期新提撥給這個獎項的金額、last_prize = 上期滾入的累積，
    彩池 = prize + last_prize；有人中時實際發出的總額 = per_prize × winner_count（含保底補足）。

    固定獎項（威力彩參～普、大樂透伍～普）：
      - 有人中：per_prize（大樂透固定獎項偶爾會依比例調降，per_prize 才是實際金額）。
      - 沒人中：games.py 的固定面額 fixed_prizes。
    浮動獎項（威力彩頭、貳；大樂透頭、貳、參、肆）：
      - 有人中（w 注）：我們會和他們均分同一筆總額，拿 總額 ÷ (w + 1)。
        總額 = per_prize × w；頭獎再取 max(總額, 保底)。保底是「頭獎總額」不是每注
        （規則原文「當期頭獎分配加計上期頭獎累積獎金後，仍未達 2 億元時，以 2 億元整計算」，
        資料裡 2 注中時各 5,000 萬、3 注中時各 33,333,333），所以保底也一起均分。
      - 沒人中：我們是唯一得主，拿整個彩池 prize + last_prize；頭獎再取 max(彩池, 保底)。
      - 屆末特例：這一期的 prize、last_prize、winner_count 全是 0（威力彩 102000104、112000104 的頭獎，
        102000104 的貳獎：彩池被移到貳獎或歸入盈餘），彩池改用上一期滾過來的 prev_pool
        （上一期沒人中時的 prize + last_prize）。這是下限，沒有算到這一期本來會提撥的金額。
    我們這一注本身多出來的提撥（約 30～50 元）忽略不計。
    較晚才新增的獎項（tier_since）在新增之前回傳 0。
    """
    if draw_date < game.tier_since.get(tier, date.min):
        return 0
    if tier not in game.floating_tiers:
        return int(per_prize) if winners > 0 else int(game.fixed_prizes.get(tier, prize))
    guarantee = jackpot_guarantee(game, draw_date) if tier == 1 else 0
    if winners > 0:
        return max(int(per_prize) * winners, guarantee) // (winners + 1)
    pool = int(prize) + int(last_prize)
    if pool == 0 and prev_pool:
        pool = prev_pool
    return max(pool, guarantee)


def load_prizes(conn: psycopg.Connection, game: str) -> dict[tuple[int, int], int]:
    """{(period, tier): 假如你中了這個獎，這一注可以拿多少（元）}，規則見 prize_value()。

    回測（backtest.py、strategy_ranking）、模擬選號對獎（sim.settle 的 prize 和 expected_prize）都用這一份。
    """
    g = GAMES[game]
    rows = conn.execute(
        """SELECT p.period, p.tier, d.draw_date, p.prize, p.last_prize, p.winner_count, p.per_prize
           FROM prizes p JOIN draws d USING (game, period) WHERE p.game = %s ORDER BY p.tier, p.period""",
        (game,)).fetchall()
    out: dict[tuple[int, int], int] = {}
    prev: dict[int, int] = {}   # tier -> 滾到下一期的累積（上一期沒人中時的 prize + last_prize）
    for period, tier, draw_date, prize, last, winners, per in rows:
        prize, last, winners, per = int(prize or 0), int(last or 0), int(winners or 0), int(per or 0)
        out[(period, tier)] = prize_value(g, tier, draw_date, prize, last, winners, per, prev.get(tier))
        prev[tier] = prize + last if winners == 0 else 0
    return out


def latest_period(conn: psycopg.Connection, game: str) -> int:
    row = conn.execute("SELECT max(period) FROM draws WHERE game = %s", (game,)).fetchone()
    if not row or row[0] is None:
        raise RuntimeError(f"{game} 還沒有任何開獎資料，先跑 lotto backfill")
    return int(row[0])
