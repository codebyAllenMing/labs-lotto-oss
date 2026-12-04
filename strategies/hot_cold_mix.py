"""冷熱混搭策略：最近 window 期出現最多的 3 個號碼＋出現最少的 3 個號碼。第二區選最常出現的。

開獎為隨機，過去出現多或少都不影響下一期的機率；這個策略是拿來和隨機選號對照用的。
"""

from labs_lotto.lab.base import Pick, extra_counts, main_counts, top

META = {"title": "冷熱混搭策略（3 熱 + 3 冷）", "games": ["super638", "lotto649"]}
PARAMS = {"window": 50}


def pick(history, game, params):
    pool = range(1, game.main_max + 1)
    counts = main_counts(history, params["window"])
    hot = top(counts, 3, pool)
    cold = top(counts, 3, [n for n in pool if n not in hot], reverse=False)
    extra = None
    if game.extra_zone == "second":
        extra = top(extra_counts(history, params["window"]), 1, range(1, game.extra_max + 1))[0]
    return Pick(sorted(hot + cold), extra)
