"""熱號策略：選最近 window 期出現最多次的 6 個號碼（第二區也選最常出現的）。

開獎為隨機，過去常出現的號碼不會比較容易再出現；這個策略是拿來和隨機選號對照用的。
"""

from labs_lotto.lab.base import Pick, extra_counts, main_counts, top

META = {"title": "熱號策略", "games": ["super638", "lotto649"]}
PARAMS = {"window": 100}


def pick(history, game, params):
    counts = main_counts(history, params["window"])
    main = top(counts, 6, range(1, game.main_max + 1))
    extra = None
    if game.extra_zone == "second":
        extra = top(extra_counts(history, params["window"]), 1, range(1, game.extra_max + 1))[0]
    return Pick(main, extra)
