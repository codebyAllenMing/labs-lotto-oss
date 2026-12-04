"""均衡形狀策略：隨機選一組「奇偶 3:3、大小 3:3」的號碼（大小以號碼池的一半為界）。

開獎為隨機，每一組號碼開出的機率都一樣，限制形狀不會比較容易中獎；
這個策略是拿來和電腦隨機選號對照用的。

隨機是可重現的：亂數種子由策略名稱、「這一期之前有幾期資料」和 pick_seed 參數（預設 0，例如 -p pick_seed=5）決定，
重跑結果相同；亂數和其他隨機型策略彼此獨立。
"""

from labs_lotto.lab.base import Pick, pick_rng

META = {"title": "均衡形狀策略（奇偶 3:3、大小 3:3）", "games": ["super638", "lotto649"]}
# pick_seed（預設 0）刻意不列在 PARAMS：列進去會改變已有報表的參數記錄（系列）。
PARAMS = {"max_tries": 2000}


def _ok(nums, half):
    return sum(n % 2 for n in nums) == 3 and sum(n <= half for n in nums) == 3


def pick(history, game, params):
    rng = pick_rng("balanced_shape", history, params)
    n = game.main_max
    half = n // 2  # 威力彩：小 1–19、大 20–38；大樂透：小 1–24、大 25–49
    main = None
    for _ in range(int(params["max_tries"])):
        cand = [int(x) for x in rng.choice(n, 6, replace=False) + 1]
        if _ok(cand, half):
            main = cand
            break
    if main is None:
        # 幾乎不會發生（符合條件的組合約占一成）；保底用固定的一組符合條件的號碼
        main = [1, 2, 3, n - 3, n - 2, n - 1] if n % 2 == 0 else [1, 2, 3, n - 2, n - 1, n]
    extra = int(rng.integers(1, game.extra_max + 1)) if game.extra_zone == "second" else None
    return Pick(sorted(main), extra)
