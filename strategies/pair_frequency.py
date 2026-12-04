"""常見組合：從最近 window 期最常一起開出的號碼配對開始，逐步湊成 6 個號碼。

做法（固定規則、不含隨機）：
1. 統計最近 window 期每一對號碼一起開出的次數，先選次數最多的那一對；
2. 之後每次加入「和已選號碼一起開出次數總和」最高的號碼，直到 6 個；
3. 次數相同時號碼小的優先。威力彩第二區選同一段期間最常開出的號碼。

開獎為隨機，過去常一起出現的號碼不會比較容易再一起出現，統計不能預測中獎；
這個策略是拿來和隨機選號對照用的。
"""

from collections import Counter
from itertools import combinations

from labs_lotto.lab.base import Pick, extra_counts, top

META = {"title": "常見組合（號碼配對）", "games": ["super638", "lotto649"]}
PARAMS = {"window": 300}


def pick(history, game, params):
    window = int(params["window"])
    pairs = Counter()
    for nums in history.tail(window)["numbers"]:
        pairs.update(combinations(sorted(int(n) for n in nums), 2))

    pool = range(1, game.main_max + 1)
    # 次數最多的配對；次數相同時取號碼較小的（先比小號、再比大號）
    a, b = min(combinations(pool, 2), key=lambda p: (-pairs.get(p, 0), p))
    chosen = [a, b]
    while len(chosen) < 6:
        def score(n):
            return sum(pairs.get((min(n, c), max(n, c)), 0) for c in chosen)
        chosen.append(min((n for n in pool if n not in chosen), key=lambda n: (-score(n), n)))

    extra = None
    if game.extra_zone == "second":
        extra = top(extra_counts(history, window), 1, range(1, game.extra_max + 1))[0]
    return Pick(sorted(chosen), extra)
