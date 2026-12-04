"""冷號策略：選最久沒開出的 6 個號碼（遺漏值最大）。第二區選最久沒開的。

常被說成「該輪到它了」，但每期開獎彼此獨立，遺漏再久機率也一樣。
"""

from labs_lotto.lab.base import Pick, main_gaps, top

META = {"title": "冷號策略（遺漏值最大）", "games": ["super638", "lotto649"]}
PARAMS = {}


def pick(history, game, params):
    gaps = main_gaps(history, game.main_max)
    main = top(gaps, 6, range(1, game.main_max + 1))
    extra = None
    if game.extra_zone == "second":
        last = {}
        for i, e in enumerate(history["extra"]):
            last[int(e)] = i
        n = len(history)
        extra = max(range(1, game.extra_max + 1), key=lambda x: (n - last.get(x, -1), -x))
    return Pick(main, extra)
