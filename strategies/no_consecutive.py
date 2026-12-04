"""不連號策略：隨機選一組號碼，任兩個號碼不相鄰（沒有連號），而且同一個尾數最多 2 個。

開獎為隨機，每一組號碼開出的機率都一樣，避開連號或同尾數不會比較容易中獎；
這個策略是拿來和電腦隨機選號對照用的。

隨機是可重現的：亂數種子由策略名稱、「這一期之前有幾期資料」和 pick_seed 參數（預設 0，例如 -p pick_seed=5）決定，
重跑結果相同；亂數和其他隨機型策略彼此獨立。
"""

from collections import Counter

from labs_lotto.lab.base import Pick, pick_rng

META = {"title": "不連號策略（無連號、同尾數最多 2 個）", "games": ["super638", "lotto649"]}
# pick_seed（預設 0）刻意不列在 PARAMS：列進去會改變已有報表的參數記錄（系列）。
PARAMS = {"max_tries": 2000, "max_same_digit": 2}


def _ok(nums, max_same_digit):
    s = sorted(nums)
    if any(b - a == 1 for a, b in zip(s, s[1:])):
        return False
    return max(Counter(x % 10 for x in s).values()) <= max_same_digit


def pick(history, game, params):
    rng = pick_rng("no_consecutive", history, params)
    n = game.main_max
    main = None
    for _ in range(int(params["max_tries"])):
        cand = [int(x) for x in rng.choice(n, 6, replace=False) + 1]
        if _ok(cand, int(params["max_same_digit"])):
            main = cand
            break
    if main is None:
        # 幾乎不會發生（約四到五成的組合符合）；保底用固定的一組符合條件的號碼
        main = [1, 3, 5, 7, 9, 12]
    extra = int(rng.integers(1, game.extra_max + 1)) if game.extra_zone == "second" else None
    return Pick(sorted(main), extra)
