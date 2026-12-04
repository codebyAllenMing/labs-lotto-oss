"""鄰號：選上一期開出號碼的隔壁號碼（±1），依最近 window 期出現次數排序取 6 個。

做法（固定規則、不含隨機）：
1. 候選 = 上一期每個號碼的 ±1（超出範圍的不算，上一期自己開出的號碼也不算）；
2. 依最近 window 期的出現次數由多到少取 6 個，次數相同時號碼小的優先；
3. 候選不到 6 個時，從其餘號碼（一樣排除上一期的號碼）依同樣規則補滿。
威力彩第二區：上一期第二區號碼的 ±1 之中，最近 window 期較常出現的那個。

開獎為隨機，上一期號碼的隔壁不會比較容易開出，統計不能預測中獎；
這個策略是拿來和隨機選號對照用的。
"""

from labs_lotto.lab.base import Pick, extra_counts, main_counts, top

META = {"title": "鄰號（上一期的隔壁號碼）", "games": ["super638", "lotto649"]}
PARAMS = {"window": 50}


def pick(history, game, params):
    window = int(params["window"])
    counts = main_counts(history, window)
    prev = {int(n) for n in history["numbers"].iat[-1]}
    in_range = lambda n: 1 <= n <= game.main_max
    candidates = sorted({m for n in prev for m in (n - 1, n + 1) if in_range(m)} - prev)

    rank = lambda nums, k: sorted(nums, key=lambda n: (-counts.get(n, 0), n))[:k]
    main = rank(candidates, 6)
    if len(main) < 6:
        rest = [n for n in range(1, game.main_max + 1) if n not in prev and n not in main]
        main += rank(rest, 6 - len(main))

    extra = None
    if game.extra_zone == "second":
        prev_extra = int(history["extra"].iat[-1])
        near = [n for n in (prev_extra - 1, prev_extra + 1) if 1 <= n <= game.extra_max]
        extra = top(extra_counts(history, window), 1, near)[0]
    return Pick(sorted(main), extra)
