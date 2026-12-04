"""策略的介面：strategies/*.py 會用到的型別與小工具。

選號型：def pick(history, game, params) -> Pick
自由型：def build(ctx) -> Report
"""

from __future__ import annotations

import zlib
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
import psycopg

from ..games import Game


@dataclass
class Pick:
    main: list[int]            # 6 個第一區號碼
    extra: int | None = None   # 威力彩第二區（1–8）；大樂透不用填


@dataclass
class Report:
    datasets: dict[str, pd.DataFrame]          # 名稱 -> 資料表，會寫成 report.<slug>__<名稱>
    charts: list[dict[str, Any]] = field(default_factory=list)  # [{title, dataset, option}]
    description: str | None = None


@dataclass
class Context:
    """自由型策略拿到的東西。"""
    conn: psycopg.Connection
    game: Game
    params: dict[str, Any]
    history: pd.DataFrame      # 截至 as_of 的全部開獎（舊到新）
    as_of: int


# ---------- 給策略用的小工具 ----------

def main_counts(history: pd.DataFrame, window: int | None = None) -> Counter:
    """最近 window 期（None = 全部）每個第一區號碼出現幾次。"""
    h = history if window is None else history.tail(window)
    return Counter(n for nums in h["numbers"] for n in nums)


def extra_counts(history: pd.DataFrame, window: int | None = None) -> Counter:
    h = history if window is None else history.tail(window)
    return Counter(h["extra"])


def main_gaps(history: pd.DataFrame, max_n: int) -> dict[int, int]:
    """每個號碼距離上次開出隔了幾期（從沒開過 = 總期數）。"""
    last: dict[int, int] = {}
    for i, nums in enumerate(history["numbers"]):
        for n in nums:
            last[n] = i
    total = len(history)
    return {n: total - 1 - last[n] if n in last else total for n in range(1, max_n + 1)}


def top(counter: Counter | dict, k: int, pool: range, reverse: bool = True) -> list[int]:
    """依次數取前 k 個號碼；次數相同時號碼小的優先，結果由小到大。"""
    ranked = sorted(pool, key=lambda n: (-counter.get(n, 0) if reverse else counter.get(n, 0), n))
    return sorted(ranked[:k])


def pick_rng(name: str, history: pd.DataFrame, params: dict[str, Any]) -> np.random.Generator:
    """隨機型選號策略的亂數：由策略名稱、「這一期之前有幾期資料」和 pick_seed 參數（預設 0）決定，重跑結果相同。

    名稱用 crc32 混進種子，不同策略的亂數彼此獨立（不會因為共用同一串亂數而常常選出同一組）。
    策略自己的種子叫 pick_seed，不叫 seed：seed 是回測的電腦隨機選號用的（見 runner.BACKTEST_KEYS）。
    """
    return np.random.default_rng([zlib.crc32(name.encode()), len(history), int(params.get("pick_seed", 0))])
