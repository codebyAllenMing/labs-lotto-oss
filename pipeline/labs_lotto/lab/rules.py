"""對獎規則與理論機率（純函式，不碰資料庫）。

威力彩：第一區 6 個號碼中幾個（m）＋ 第二區有沒有中（s）
大樂透：6 個號碼中幾個主號（m）＋ 特別號是否在你選的 6 個裡（s）
"""

from __future__ import annotations

from math import comb

import numpy as np

# (m, s) -> tier；s 為 0/1
SUPER638_TIERS = {
    (6, 1): 1, (6, 0): 2, (5, 1): 3, (5, 0): 4, (4, 1): 5,
    (4, 0): 6, (3, 1): 7, (2, 1): 8, (3, 0): 9, (1, 1): 10,
}
LOTTO649_TIERS = {
    (6, 0): 1, (6, 1): 1, (5, 1): 2, (5, 0): 3, (4, 1): 4,
    (4, 0): 5, (3, 1): 6, (2, 1): 7, (3, 0): 8,
}
TIER_NAMES = ["", "頭獎", "貳獎", "參獎", "肆獎", "伍獎", "陸獎", "柒獎", "捌獎", "玖獎", "普獎"]


def tier_table(game_code: str) -> dict[tuple[int, int], int]:
    return SUPER638_TIERS if game_code == "super638" else LOTTO649_TIERS


def tier_lookup_array(game_code: str) -> np.ndarray:
    """lut[m, s] = tier（0 = 沒中），給 numpy 向量化對獎用。"""
    lut = np.zeros((7, 2), dtype=np.int8)
    for (m, s), t in tier_table(game_code).items():
        lut[m, s] = t
    return lut


def tier_names(game_code: str) -> dict[int, str]:
    n = 10 if game_code == "super638" else 8
    names = {t: TIER_NAMES[t] for t in range(1, n + 1)}
    names[n] = "普獎"
    return names


def theoretical_probs(game_code: str) -> dict[int, float]:
    """買一注、各獎項的理論中獎機率（精確組合數）。"""
    probs: dict[int, float] = {}
    if game_code == "super638":
        total = comb(38, 6)
        for (m, s), t in SUPER638_TIERS.items():
            p_m = comb(6, m) * comb(32, 6 - m) / total
            p_s = 1 / 8 if s else 7 / 8
            probs[t] = probs.get(t, 0) + p_m * p_s
    else:
        total = comb(49, 6)
        for (m, s), t in LOTTO649_TIERS.items():
            p_m = comb(6, m) * comb(43, 6 - m) / total
            # 主號中 m 個時，你剩下的 6-m 個號碼都在另外 43 個裡，特別號落在其中的機率 (6-m)/43
            p_s = (6 - m) / 43 if s else 1 - (6 - m) / 43
            if m == 6:
                p_s = 1.0 if s == 0 else 0.0   # 中 6 個主號就是頭獎，特別號無關
            probs[t] = probs.get(t, 0) + p_m * p_s
    return dict(sorted(probs.items()))
