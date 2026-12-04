"""和值置中策略：隨機選一組號碼，6 個號碼的總和落在歷史和值的中間 50%（第 25–75 百分位）。

開獎為隨機，每一組號碼開出的機率都一樣；和值落在中間的組合只是「數量比較多」，
單獨一組並不會比較容易中獎。這個策略是拿來和電腦隨機選號對照用的。

百分位只用這一期之前的開獎計算。隨機是可重現的：亂數種子由策略名稱、「這一期之前有幾期資料」和 pick_seed 參數
（預設 0，例如 -p pick_seed=5）決定，重跑結果相同；亂數和其他隨機型策略彼此獨立。
"""

import numpy as np

from labs_lotto.lab.base import Pick, pick_rng

META = {"title": "和值置中策略（歷史和值中間 50%）", "games": ["super638", "lotto649"]}
# pick_seed（預設 0）刻意不列在 PARAMS：列進去會改變已有報表的參數記錄（系列）。
PARAMS = {"max_tries": 2000, "lower_pct": 25, "upper_pct": 75}


def pick(history, game, params):
    rng = pick_rng("sum_center", history, params)
    n = game.main_max
    sums = np.fromiter((sum(nums) for nums in history["numbers"]), dtype=np.int64, count=len(history))
    lo, hi = np.percentile(sums, [params["lower_pct"], params["upper_pct"]])
    mid = (lo + hi) / 2
    main, best = None, None
    for _ in range(int(params["max_tries"])):
        cand = [int(x) for x in rng.choice(n, 6, replace=False) + 1]
        s = sum(cand)
        if lo <= s <= hi:
            main = cand
            break
        if best is None or abs(s - mid) < abs(sum(best) - mid):
            best = cand
    if main is None:
        main = best  # 幾乎不會發生（約一半的組合符合）；保底用試過最接近中間的一組
    extra = int(rng.integers(1, game.extra_max + 1)) if game.extra_zone == "second" else None
    return Pick(sorted(main), extra)
