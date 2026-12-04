"""自由型範例：第一區 6 個號碼總和的分布，和完全隨機時的理論分布對照。

說明文字的結論由卡方適合度檢定算出（兩端理論期數不到 5 的和值併成一組），不是固定寫死。
開獎為隨機，統計不能預測中獎。
"""

import math
from itertools import combinations

import pandas as pd

from labs_lotto.lab.base import Report

META = {"title": "號碼和值分布", "games": ["super638", "lotto649"]}
PARAMS = {}


def chi_square(observed: list[int], expected: list[float], min_expected: float = 5.0) -> tuple[float, int, float]:
    """卡方適合度檢定：相鄰和值依序合併到理論期數 ≥ min_expected，回傳（卡方值、自由度、p 值）。

    p 值用 Wilson–Hilferty 近似（自由度幾十以上時很準），不另外依賴 scipy。
    """
    bins_o, bins_e, o, e = [], [], 0.0, 0.0
    for ob, ex in zip(observed, expected):
        o, e = o + ob, e + ex
        if e >= min_expected:
            bins_o.append(o)
            bins_e.append(e)
            o, e = 0.0, 0.0
    if bins_e:                      # 尾端不夠的併進最後一組
        bins_o[-1] += o
        bins_e[-1] += e
    k = len(bins_e) - 1
    if k < 1:
        return 0.0, 0, 1.0
    stat = sum((a - b) ** 2 / b for a, b in zip(bins_o, bins_e))
    z = ((stat / k) ** (1 / 3) - (1 - 2 / (9 * k))) / math.sqrt(2 / (9 * k))
    return stat, k, 0.5 * math.erfc(z / math.sqrt(2))


def build(ctx):
    sums = ctx.history["numbers"].map(sum)
    observed = sums.value_counts().sort_index()

    # 理論分布：所有 C(N, 6) 種組合的和值次數（威力彩約 276 萬、大樂透約 1398 萬組，跑一次幾秒）
    n = ctx.game.main_max
    theo = pd.Series(0, index=range(21, 6 * n - 14))
    for combo in combinations(range(1, n + 1), 6):
        theo[sum(combo)] += 1
    total = len(ctx.history)
    df = pd.DataFrame({"sum": theo.index})
    df["observed"] = df["sum"].map(observed).fillna(0).astype(int)
    df["expected"] = (theo.values / theo.sum() * total).round(3)

    return Report(
        datasets={"dist": df},
        charts=[{
            "title": f"和值分布（{total} 期）", "dataset": "dist",
            "option": {
                "tooltip": {"trigger": "axis"}, "legend": {},
                "xAxis": {"type": "category", "name": "和值"}, "yAxis": {"type": "value", "name": "期數"},
                "dataZoom": [{"type": "inside"}],
                "series": [
                    {"name": "實際", "type": "bar", "encode": {"x": "sum", "y": "observed"}},
                    {"name": "隨機理論", "type": "line", "symbol": "none", "smooth": True,
                     "encode": {"x": "sum", "y": "expected"}},
                ],
            },
        }],
        description=describe(total, df),
    )


def describe(total: int, df: pd.DataFrame) -> str:
    stat, k, p = chi_square(df["observed"].tolist(), (df["expected"] / df["expected"].sum() * total).tolist())
    if p >= 0.05:
        lead = "六個號碼加起來的和值，分布和純隨機的理論沒有明顯差別。"
        note = "p ≥ 0.05，實際分布和隨機理論沒有顯著差異。"
    else:
        lead = "和值分布和隨機理論有點差異，但這種程度純隨機時也約有 5% 的機會出現，不代表有偏向可以利用。"
        note = "p < 0.05。也可能只是期數太少。"
    detail = f"共 {total} 期。卡方適合度檢定：卡方 {stat:.1f}、自由度 {k}、p = {p:.3f}。{note}"
    return f"{lead}\n\n{detail}\n\n開獎為隨機，統計不能預測中獎。"
