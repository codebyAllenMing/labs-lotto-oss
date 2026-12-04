"""把 API 資料解析、檢查後寫進 Postgres，以及找出缺漏的期別。"""

from __future__ import annotations

import logging
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from psycopg import Connection
from psycopg.types.json import Jsonb

from .config import DRAW_READY_HOUR, TZ
from .games import Game

log = logging.getLogger(__name__)


class ParseError(ValueError):
    pass


@dataclass
class Prize:
    tier: int
    tier_key: str
    prize: int | None
    last_prize: int | None
    winner_count: int | None
    per_prize: int | None


@dataclass
class Draw:
    game: str
    period: int
    draw_date: date
    redeemable_date: date | None
    numbers: list[int]
    extra: int
    appear_order: list[int]
    sell_amount: int | None
    total_amount: int | None
    raw: dict
    prizes: list[Prize] = field(default_factory=list)


def _d(s: str | None) -> date | None:
    return date.fromisoformat(s[:10]) if s else None


def parse(game: Game, item: dict) -> Draw:
    period = int(item["period"])
    size = [int(n) for n in item["drawNumberSize"]]
    appear = [int(n) for n in item["drawNumberAppear"]]
    if len(size) != 7 or len(appear) != 7:
        raise ParseError(f"{game.code} {period}：號碼數量不是 7（{size}）")
    main, extra = size[:6], size[6]

    if main != sorted(main) or len(set(main)) != 6:
        raise ParseError(f"{game.code} {period}：第一區不是 6 個由小到大的不重複號碼（{main}）")
    if not all(1 <= n <= game.main_max for n in main):
        raise ParseError(f"{game.code} {period}：第一區超出 1–{game.main_max}（{main}）")
    if not 1 <= extra <= game.extra_max:
        raise ParseError(f"{game.code} {period}：{game.extra_zone} 超出 1–{game.extra_max}（{extra}）")
    if game.extra_zone == "special" and extra in main:
        raise ParseError(f"{game.code} {period}：特別號 {extra} 與第一區重複")
    if sorted(appear[:6]) != main or appear[6] != extra:
        raise ParseError(f"{game.code} {period}：開出順序與號碼不一致（{appear} vs {size}）")

    prizes: list[Prize] = []
    for key, val in item.items():
        if not (isinstance(val, dict) and key.endswith("Assign")):
            continue
        tier = game.tiers.get(key)
        if tier is None:
            raise ParseError(f"{game.code} {period}：不認得的獎項欄位 {key}，請更新 games.py")
        prizes.append(Prize(tier, key, val.get("prize"), val.get("lastPrize"),
                            val.get("winnerCount"), val.get("perPrize")))

    return Draw(
        game=game.code,
        period=period,
        draw_date=_d(item["lotteryDate"]),
        redeemable_date=_d(item.get("redeemableDate")),
        numbers=main,
        extra=extra,
        appear_order=appear,
        sell_amount=item.get("sellAmount"),
        total_amount=item.get("totalAmount"),
        raw=item,
        prizes=sorted(prizes, key=lambda p: p.tier),
    )


def upsert(conn: Connection, draws: list[Draw]) -> int:
    """寫入（同期別會覆蓋），回傳新增的期數。"""
    new = 0
    with conn.transaction(), conn.cursor() as cur:
        for d in draws:
            cur.execute(
                """
                INSERT INTO draws (game, period, draw_date, redeemable_date, numbers, extra,
                                   appear_order, sell_amount, total_amount, raw)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (game, period) DO UPDATE SET
                    draw_date = EXCLUDED.draw_date, redeemable_date = EXCLUDED.redeemable_date,
                    numbers = EXCLUDED.numbers, extra = EXCLUDED.extra,
                    appear_order = EXCLUDED.appear_order, sell_amount = EXCLUDED.sell_amount,
                    total_amount = EXCLUDED.total_amount, raw = EXCLUDED.raw, fetched_at = now()
                RETURNING (xmax = 0) AS inserted
                """,
                (d.game, d.period, d.draw_date, d.redeemable_date, d.numbers, d.extra,
                 d.appear_order, d.sell_amount, d.total_amount, Jsonb(d.raw)),
            )
            new += bool(cur.fetchone()[0])

            cur.execute("DELETE FROM draw_numbers WHERE game = %s AND period = %s", (d.game, d.period))
            extra_zone = "second" if d.game == "super638" else "special"
            rows = [(d.game, d.period, "main", n, d.appear_order.index(n) + 1) for n in d.numbers]
            rows.append((d.game, d.period, extra_zone, d.extra, 7))
            cur.executemany(
                "INSERT INTO draw_numbers (game, period, zone, number, appear_order) VALUES (%s,%s,%s,%s,%s)",
                rows,
            )

            cur.execute("DELETE FROM prizes WHERE game = %s AND period = %s", (d.game, d.period))
            cur.executemany(
                """INSERT INTO prizes (game, period, tier, tier_key, prize, last_prize, winner_count, per_prize)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                [(d.game, d.period, p.tier, p.tier_key, p.prize, p.last_prize, p.winner_count, p.per_prize)
                 for p in d.prizes],
            )
    return new


def log_fetch(conn: Connection, command: str, game: Game, month: date, ok: bool,
              rows: int | None = None, new_rows: int | None = None, message: str | None = None) -> None:
    conn.execute(
        """INSERT INTO fetch_log (command, game, month, ok, rows, new_rows, message)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (command, game.code, month, ok, rows, new_rows, message),
    )
    conn.commit()


# ---------- 缺漏檢查 ----------

def find_period_gaps(periods: list[int]) -> list[int]:
    """期別 = 民國年 * 1_000_000 + 當年序號；回傳每年序號中間缺掉的期別。"""
    by_year: dict[int, set[int]] = {}
    for p in periods:
        by_year.setdefault(p // 1_000_000, set()).add(p % 1_000_000)
    missing = []
    for i, (year, seqs) in enumerate(sorted(by_year.items())):
        # 最早那一年可能是從年中開始回補（backfill --since），從已有的最小序號算起
        start = min(seqs) if i == 0 else 1
        missing += [year * 1_000_000 + s for s in range(start, max(seqs) + 1) if s not in seqs]
    return missing


def load_special_dates(path: Path | None = None) -> dict[str, set[date]]:
    """讀 special_draws.toml，回傳 {彩種: {特殊開獎日}}。"""
    from . import config
    path = path or config.SPECIAL_DRAWS_FILE
    out: dict[str, set[date]] = {}
    if not path.exists():
        return out
    for e in tomllib.loads(path.read_text()).get("draw", []):
        if "date" in e:
            days = [e["date"]]
        else:
            start, end = e["from"], e["to"]
            if end < start:
                raise ValueError(f"special_draws.toml：{e} 的 to 早於 from")
            days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        out.setdefault(e["game"], set()).update(days)
    return out


def is_draw_day(game: Game, d: date, special: set[date] | None = None) -> bool:
    if special is None:
        special = load_special_dates().get(game.code, set())
    return d >= game.first_month and (d.isoweekday() in game.draw_dows or d in special)


def expected_draw_dates(game: Game, now: datetime, lookback_days: int = 7,
                        special: set[date] | None = None) -> list[date]:
    """最近 lookback_days 天內應該開獎的日期（例行星期 + special_draws.toml）；今天要過了 21 點才算。"""
    if special is None:
        special = load_special_dates().get(game.code, set())
    now = now.astimezone(TZ)
    out = []
    for i in range(lookback_days, -1, -1):
        d = now.date() - timedelta(days=i)
        if not is_draw_day(game, d, special):
            continue
        if d == now.date() and now.hour < DRAW_READY_HOUR:
            continue
        out.append(d)
    return out


def month_of(d: date) -> date:
    return d.replace(day=1)
