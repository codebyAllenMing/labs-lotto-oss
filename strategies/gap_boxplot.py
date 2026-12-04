"""自由型：每個號碼「隔幾期才再開出」的分布（箱形圖），和目前遺漏期數、理論分布對照。

每期獨立時，同一個號碼兩次開出的間隔是幾何分布：每期開出機率 p = 6/N（第二區 1/8），
間隔 k 期的機率 = (1-p)^(k-1) × p（連續兩期都開出 = 間隔 1）。
「目前遺漏」用同樣的算法：上次開出到下一期是第幾期（上一期剛開出 = 1），所以可以直接和箱形圖、理論值比。
目前遺漏很久的號碼，下一期開出的機率仍然是 p（沒有「該開了」這回事）。
開獎為隨機，統計不能預測中獎。
"""

import math

import numpy as np
import pandas as pd

from labs_lotto.lab.base import Report

META = {"title": "號碼間隔分布（箱形圖）", "games": ["super638", "lotto649"]}
PARAMS = {}


def geom_quantile(p: float, q: float) -> int:
    """幾何分布（間隔 ≥ 1）的 q 分位數。"""
    return max(1, math.ceil(math.log(1 - q) / math.log(1 - p)))


def gap_table(draws: list, pool: int, p: float) -> pd.DataFrame:
    last: dict[int, int] = {}
    gaps: dict[int, list[int]] = {n: [] for n in range(1, pool + 1)}
    for t, nums in enumerate(draws):
        for n in nums:
            if n in last:
                gaps[n].append(t - last[n])
            last[n] = t
    total = len(draws)
    rows = []
    for n in range(1, pool + 1):
        g = np.array(gaps[n]) if gaps[n] else np.array([total])
        q = np.percentile(g, [5, 25, 50, 75, 95])
        rows.append({
            "號碼": n,
            "下緣（5%）": float(q[0]), "Q1": float(q[1]), "中位數": float(q[2]), "Q3": float(q[3]), "上緣（95%）": float(q[4]),
            "平均間隔": round(float(g.mean()), 2), "最長間隔": int(g.max()), "開出次數": len(gaps[n]) + (1 if n in last else 0),
            # 和間隔同一套算法（從 1 起算）：如果下一期開出，這次的間隔就是這個數字
            "目前遺漏": total - last[n] if n in last else total + 1,
            "理論中位數": geom_quantile(p, 0.5), "理論平均": round(1 / p, 2),
        })
    return pd.DataFrame(rows)


def chart(title: str, dataset: str, p: float) -> dict:
    return {
        "title": title, "dataset": dataset,
        "option": {
            "tooltip": {"trigger": "axis"}, "legend": {},
            "xAxis": {"type": "category", "name": "號碼"},
            "yAxis": {"type": "value", "name": "隔幾期"},
            "series": [
                {"name": "歷史間隔（5%–95%）", "type": "boxplot",
                 "encode": {"x": "號碼", "y": ["下緣（5%）", "Q1", "中位數", "Q3", "上緣（95%）"]}},
                {"name": "理論中位數", "type": "line", "symbol": "none", "encode": {"x": "號碼", "y": "理論中位數"}},
                {"name": "目前遺漏（實際）", "type": "scatter", "symbolSize": 8, "encode": {"x": "號碼", "y": "目前遺漏"}},
            ],
        },
    }


def build(ctx):
    g = ctx.game
    h = ctx.history
    p_main = 6 / g.main_max
    main = gap_table(h["numbers"].tolist(), g.main_max, p_main)
    datasets = {"main": main}
    charts = [chart("第一區：每個號碼隔幾期才再開出（箱子是 25%–75%，鬚是 5%–95%）", "main", p_main),
              {"title": "第一區明細", "dataset": "main", "type": "table"}]
    if g.extra_zone == "second":
        p2 = 1 / g.extra_max
        sec = gap_table([[e] for e in h["extra"]], g.extra_max, p2)
        datasets["second"] = sec
        charts += [chart("第二區：每個號碼隔幾期才再開出", "second", p2),
                   {"title": "第二區明細", "dataset": "second", "type": "table"}]

    longest = main.sort_values("目前遺漏", ascending=False).iloc[0]
    desc = (
        "號碼「很久沒開」不代表快開了：每期開獎獨立，遺漏再久，下一期的機率都一樣。\n\n"
        f"目前遺漏最久的是 {int(longest['號碼']):02d}（{int(longest['目前遺漏'])} 期），"
        f"它下一期開出的機率仍然是 {round(100 * p_main, 2)}%。\n\n"
        f"截至第 {ctx.as_of} 期，共 {len(h)} 期。一個號碼兩次開出的間隔是幾何分布，"
        f"第一區理論中位數 {geom_quantile(p_main, 0.5)} 期、平均 {round(1 / p_main, 2)} 期。"
        "目前遺漏和間隔用同一套算法（上一期剛開出 = 1）。\n\n"
        "開獎為隨機，統計不能預測中獎。"
    )
    return Report(datasets=datasets, charts=charts, description=desc)
