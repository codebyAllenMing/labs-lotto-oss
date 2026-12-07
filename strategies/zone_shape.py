"""自由型：第一區 6 個號碼落在各個區塊的「形狀」，分近半年／近一年／近三年／全部統計，和純隨機的理論機率對照。

威力彩第一區分 4 個區塊：01–09、10–19、20–29、30–38。每期 6 個號碼落在各區塊的個數，例如
05 10 23 29 37 38 → 1-1-2-2（依區塊順序）。
- 不分區的形狀：把個數由大到小排（1-1-2-2 和 2-2-1-1 都是 2-2-1-1），共 9 種。
- 分區的形狀：照區塊順序（1-1-2-2 ≠ 2-2-1-1），共 84 種。
- 第二區（01–08）：小 1–4、大 5–8。

理論機率：多變量超幾何分布（每個區塊的號碼數不一樣：9、10、10、9 個，所以各區平均開出的個數也不一樣）。
近半年只有 50 多期，比例上下跳動很正常；期數越多越接近理論值。
開獎為隨機，統計不能預測中獎。
"""

from __future__ import annotations

import math
from collections import Counter
from datetime import timedelta
from itertools import product

import pandas as pd
from scipy.stats import chi2

from labs_lotto.lab.base import Report

META = {"title": "區塊分布形狀（01–09／10–19／20–29／30–38）", "games": ["super638"]}
PARAMS = {}

# 每個彩種的區塊（之後加大樂透：01–09、10–19、20–29、30–39、40–49）
ZONES = {
    "super638": [(1, 9), (10, 19), (20, 29), (30, 38)],
}
# 時間範圍：從最後一期往前算的天數（None = 全部）
WINDOWS = [("近半年", 182), ("近一年", 365), ("近三年", 3 * 365), ("全部", None)]
RECENT = 52  # 近期走勢畫幾期
RECENT_BALLS = 12  # 「最近幾期開了哪些號碼」列幾期


def zone_label(z: tuple[int, int]) -> str:
    return f"{z[0]:02d}–{z[1]:02d}"


def theory(zones: list[tuple[int, int]], pool: int, k: int = 6) -> dict[tuple[int, ...], float]:
    """分區形狀（依區塊順序的個數）的理論機率。"""
    sizes = [b - a + 1 for a, b in zones]
    total = math.comb(pool, k)
    out = {}
    for c in product(*(range(min(k, s) + 1) for s in sizes)):
        if sum(c) == k:
            out[c] = math.prod(math.comb(s, x) for s, x in zip(sizes, c)) / total
    return out


def shape_of(nums: list[int], zones: list[tuple[int, int]]) -> tuple[int, ...]:
    return tuple(sum(a <= n <= b for n in nums) for a, b in zones)


def fmt(c: tuple[int, ...]) -> str:
    return "-".join(map(str, c))


def unordered(c: tuple[int, ...]) -> str:
    return fmt(tuple(sorted(c, reverse=True)))


def chi_square(obs: list[float], exp: list[float], min_exp: float = 5.0) -> tuple[float, int, float]:
    """依理論機率由大到小合併尾端，讓每組期望 ≥ min_exp，回傳（卡方、自由度、p）。"""
    pairs = sorted(zip(exp, obs), reverse=True)
    bo, be, o, e = [], [], 0.0, 0.0
    for ex, ob in pairs:
        o, e = o + ob, e + ex
        if e >= min_exp:
            bo.append(o); be.append(e); o, e = 0.0, 0.0
    if be:
        bo[-1] += o; be[-1] += e
    k = len(be) - 1
    if k < 1:
        return 0.0, 0, 1.0
    stat = sum((a - b) ** 2 / b for a, b in zip(bo, be))
    return stat, k, float(chi2.sf(stat, k))


def build(ctx):
    game = ctx.game
    zones = ZONES[game.code]
    labels = [zone_label(z) for z in zones]
    h = ctx.history.copy()
    h["shape"] = h["numbers"].map(lambda ns: shape_of(ns, zones))
    last = h["draw_date"].iloc[-1]

    windows = []
    for name, days in WINDOWS:
        sel = h if days is None else h[h["draw_date"] > last - timedelta(days=days)]
        windows.append((name, sel))
    wnames = [f"{n}（{len(s)} 期）" for n, s in windows]   # 圖例用（含期數）
    wcols = [n for n, _ in windows]                          # 表格欄名用（短，表頭才不會擠）

    theo_o = theory(zones, game.main_max)
    theo_u: Counter = Counter()
    for c, p in theo_o.items():
        theo_u[unordered(c)] += p

    # ---------- 1. 不分區的形狀 ----------
    rows = []
    for shape, p in sorted(theo_u.items(), key=lambda kv: -kv[1]):
        r = {"形狀": shape, "理論（%）": round(p * 100, 2)}
        for wn, (_, sel) in zip(wcols, windows):
            cnt = sum(unordered(c) == shape for c in sel["shape"])
            r[wn] = round(cnt / len(sel) * 100, 1) if len(sel) else 0.0
        r["全部期數"] = int(sum(unordered(c) == shape for c in h["shape"]))
        r["全部理論期數"] = round(p * len(h), 1)
        rows.append(r)
    shape_u = pd.DataFrame(rows)

    # ---------- 2. 分區的形狀（前 20 種，依理論機率） ----------
    rows = []
    allc = Counter(h["shape"])
    for c, p in sorted(theo_o.items(), key=lambda kv: -kv[1]):
        r = {"形狀": fmt(c), "理論（%）": round(p * 100, 2)}
        for wn, (_, sel) in zip(wcols, windows):
            cnt = sum(x == c for x in sel["shape"])
            r[wn] = round(cnt / len(sel) * 100, 1) if len(sel) else 0.0
        r["全部期數"] = int(allc.get(c, 0))
        r["實際 ÷ 理論"] = round(allc.get(c, 0) / (p * len(h)), 2) if p > 0 else None
        rows.append(r)
    shape_o_all = pd.DataFrame(rows)
    shape_o = shape_o_all.head(20).reset_index(drop=True)

    # ---------- 3. 每一區各開幾個 ----------
    sizes = [b - a + 1 for a, b in zones]
    zone_ds = {}
    for zi, (lab, s) in enumerate(zip(labels, sizes)):
        rows = []
        for x in range(0, 7):
            p = math.comb(s, x) * math.comb(game.main_max - s, 6 - x) / math.comb(game.main_max, 6) if x <= s else 0.0
            if p < 1e-4 and x > 4:
                continue
            r = {"個數": f"{x} 個", "理論（%）": round(p * 100, 2)}
            for wn, (_, sel) in zip(wcols, windows):
                cnt = sum(c[zi] == x for c in sel["shape"])
                r[wn] = round(cnt / len(sel) * 100, 1) if len(sel) else 0.0
            rows.append(r)
        zone_ds[f"zone{zi + 1}"] = pd.DataFrame(rows)

    avg_rows = []
    for zi, (lab, s) in enumerate(zip(labels, sizes)):
        r = {"區塊": lab, "號碼數": s, "理論平均": round(6 * s / game.main_max, 2)}
        for wn, (_, sel) in zip(wcols, windows):
            r[wn] = round(sum(c[zi] for c in sel["shape"]) / len(sel), 2) if len(sel) else 0.0
        avg_rows.append(r)
    zone_avg = pd.DataFrame(avg_rows)

    # 最近 12 期：每一區開出哪些號碼（新到舊）
    ball_rows = []
    for _, row in h.tail(RECENT_BALLS).iloc[::-1].iterrows():
        r = {"期別": str(row["period"]), "日期": str(row["draw_date"])}
        for (a, b), lab in zip(zones, labels):
            got = sorted(n for n in row["numbers"] if a <= n <= b)
            r[lab] = " ".join(f"{n:02d}" for n in got) if got else "－"
        r["形狀"] = fmt(row["shape"])
        r["第二區"] = f"{int(row['extra']):02d}"
        ball_rows.append(r)
    recent_balls = pd.DataFrame(ball_rows)

    # ---------- 4. 近期走勢（格子圖） ----------
    recent = h.tail(RECENT)
    strip = []
    for _, row in recent.iterrows():
        for lab, x in zip(labels, row["shape"]):
            strip.append({"期別": str(row["period"]), "日期": str(row["draw_date"]), "區塊": lab, "個數": int(x),
                          "形狀": fmt(row["shape"])})
    strip_df = pd.DataFrame(strip)

    # ---------- 5. 第二區：小 1–4／大 5–8 ----------
    ex_rows = []
    half = game.extra_max // 2
    for wn, (_, sel) in zip(wnames, windows):
        n = len(sel)
        small = int((sel["extra"] <= half).sum())
        ex_rows.append({"時間範圍": wn, f"小（01–{half:02d}）": round(small / n * 100, 1) if n else 0.0,
                        f"大（{half + 1:02d}–{game.extra_max:02d}）": round((n - small) / n * 100, 1) if n else 0.0,
                        "理論（%）": 50.0, "期數": n})
    extra_df = pd.DataFrame(ex_rows)

    # ---------- 說明：每個時間範圍的卡方檢定（不分區形狀） ----------
    tests = []
    for (name, sel), wn in zip(windows, wnames):
        n = len(sel)
        obs = [sum(unordered(c) == s for c in sel["shape"]) for s in theo_u]
        exp = [theo_u[s] * n for s in theo_u]
        stat, k, p = chi_square(obs, exp)
        tests.append((wn, stat, k, p))
    tests_df = pd.DataFrame([{"時間範圍": wn, "卡方": round(st, 2), "自由度": k, "p 值": round(p, 3),
                              "和隨機比": "沒有顯著差異" if p >= 0.05 else "有差異（也可能只是期數太少或剛好）"}
                             for wn, st, k, p in tests])
    sig = [wn for wn, _, _, p in tests if p < 0.05]
    lead = ("四個時間範圍的形狀分布，和純隨機的理論都沒有顯著差異。" if not sig
            else f"{'、'.join(sig)}的形狀分布和理論有差異；但同時檢查四個時間範圍，偶爾有一個「顯著」本來就很常見，不代表有偏向可以利用。")
    top = shape_u.iloc[0]
    desc = (
        f"{lead}\n\n"
        f"截至第 {ctx.as_of} 期（{last}）。時間範圍：{'、'.join(wnames)}。區塊：{'、'.join(labels)}，號碼數分別是 {'、'.join(map(str, sizes))} 個，"
        f"所以每期各區平均開出 {'、'.join(str(round(6 * s / game.main_max, 2)) for s in sizes)} 個。\n"
        f"最常見的形狀是 {top['形狀']}（理論 {top['理論（%）']}%），其次是 {shape_u.iloc[1]['形狀']}；"
        "6 個號碼全擠在同一區（6-0-0-0）的理論機率不到萬分之一。\n\n"
        "近半年只有 50 多期，比例上下跳動 5 個百分點以上很常見；期數越多越接近理論值。"
        "某個形狀最近比較少出現，不代表下一期比較容易出現。\n\n"
        "開獎為隨機，統計不能預測中獎。"
    )

    # 四個時間範圍用色相明顯不同的顏色：洋紅／琥珀／綠／灰；理論是墨色虛線
    colors = ["token:accent", "token:warn", "token:good", "token:muted"]

    def grouped(title, dataset, xfield, xname, height=None):
        series = [{"name": wn, "type": "bar", "itemStyle": {"color": col}, "encode": {"x": xfield, "y": wc}}
                  for wn, wc, col in zip(wnames, wcols, colors)]
        series.append({"name": "理論", "type": "line", "symbol": "circle", "symbolSize": 6,
                       "lineStyle": {"type": "dashed"}, "itemStyle": {"color": "token:ink"},
                       "encode": {"x": xfield, "y": "理論（%）"}})
        c = {"title": title, "dataset": dataset, "option": {
            "tooltip": {"trigger": "axis"}, "legend": {},
            "xAxis": {"type": "category", "name": xname}, "yAxis": {"type": "value", "name": "%"},
            "series": series}}
        if height:
            c["height"] = height
        return c


    def radar(title, dataset, axes, ratios):
        """雷達圖：每個軸是「實際 ÷ 理論」，用對數刻度（log2）畫：中間那圈 = 理論，
        最外圈 = 2 倍以上，圓心 = 一半以下；多一倍和少一半離理論一樣遠。"""
        def lg(r):
            return round(max(-1.0, min(1.0, math.log2(r))) if r > 0 else -1.0, 3)
        data = [{"name": wn, "value": [lg(r) for r in vals], "itemStyle": {"color": col},
                 "lineStyle": {"color": col, "width": 2}, "symbolSize": 4}
                for wn, vals, col in zip(wnames, ratios, colors)]
        data.append({"name": "理論", "value": [0.0] * len(axes), "symbol": "none",
                     "itemStyle": {"color": "token:ink"}, "lineStyle": {"color": "token:ink", "type": "dashed", "width": 1.5}})
        return {"title": title, "dataset": dataset, "height": 480, "heightCompact": 340, "option": {
            "tooltip": {"show": False}, "legend": {"data": [*wnames, "理論"]},
            "radar": {"indicator": [{"name": a, "min": -1, "max": 1} for a in axes],
                      "center": ["50%", "56%"], "radius": "62%", "splitNumber": 4,
                      "axisName": {"color": "token:ink2"},
                      "splitArea": {"show": False},
                      "splitLine": {"lineStyle": {"color": "token:rule"}},
                      "axisLine": {"lineStyle": {"color": "token:rule"}}},
            "series": [{"name": title, "type": "radar", "data": data}]}}

    # 雷達 1：常見形狀（理論 ≥ 2%）的實際 ÷ 理論
    common = shape_u[shape_u["理論（%）"] >= 2]
    radar_shapes = radar("各形狀：實際 ÷ 理論（雷達圖。虛線那圈 = 理論；往外 = 比理論多，最外圈 = 2 倍；往內 = 比理論少，圓心 = 一半以下）",
                         "shape_u", list(common["形狀"]),
                         [[r[wn] / r["理論（%）"] for _, r in common.iterrows()] for wn in wcols])

    # 雷達 2：第二區 8 個號碼，各自開出的比例 ÷ 理論（1/8）
    ex_num_rows = []
    for x in range(1, game.extra_max + 1):
        r = {"號碼": f"{x:02d}", "理論（%）": round(100 / game.extra_max, 2)}
        for wn, (_, sel) in zip(wcols, windows):
            r[wn] = round(int((sel["extra"] == x).sum()) / len(sel) * 100, 1) if len(sel) else 0.0
        r["全部期數"] = int((h["extra"] == x).sum())
        ex_num_rows.append(r)
    extra_num = pd.DataFrame(ex_num_rows)
    radar_extra = radar("第二區各號碼：實際 ÷ 理論（雷達圖，看法同上）", "extra_num", list(extra_num["號碼"]),
                        [[r[wn] / r["理論（%）"] for _, r in extra_num.iterrows()] for wn in wcols])

    charts = [
        {"type": "section", "title": "不分區的形狀（2-2-1-1 和 1-1-2-2 算同一種）"},
        grouped("各形狀出現的比例：四個時間範圍 vs 理論", "shape_u", "形狀", "形狀"),
        {"title": "各形狀明細（表內數字是 %）", "dataset": "shape_u", "type": "table"},
        {"title": "和隨機比：卡方檢定", "dataset": "tests", "type": "table"},
        radar_shapes,
        {"type": "section", "title": "分區的形狀（照 " + "／".join(labels) + " 的順序）"},
        {"title": "最常見的 20 種（依理論機率排序；形狀照 " + "／".join(labels) + " 的順序；表內數字是 %）", "dataset": "shape_o", "type": "table"},
        {"type": "section", "title": "每一區各開幾個"},
        {"title": f"最近 {RECENT_BALLS} 期：每一區開出哪些號碼（新到舊）", "dataset": "recent_balls", "type": "table"},
        *[grouped(f"{lab}：每期開出幾個", f"zone{i + 1}", "個數", "個數", height=360) for i, lab in enumerate(labels)],
        {"type": "section", "title": f"近 {RECENT} 期走勢"},
        {"title": f"最近 {RECENT} 期：每一區開了幾個", "dataset": "strip", "height": 300, "heightCompact": 260,
         "option": {
             "tooltip": {"trigger": "item"},
             "xAxis": {"type": "category", "name": "期別", "axisLabel": {"show": False}},
             "yAxis": {"type": "category", "inverse": True, "data": labels},
             "visualMap": {"min": 0, "max": 4, "scheme": "sequential", "calculable": False, "orient": "horizontal", "left": "center",
                           "bottom": 0, "dimension": "個數", "text": ["4 個以上", "0 個"]},
             "series": [{"name": "個數", "type": "heatmap",
                         "encode": {"x": "期別", "y": "區塊", "value": "個數",
                                    "tooltip": ["期別", "日期", "區塊", "個數", "形狀"]}}],
         }},
        {"type": "section", "title": "第二區（01–08）"},
        radar_extra,
        {"title": "第二區各號碼開出比例（%）", "dataset": "extra_num", "type": "table"},
        {"title": "第二區大小比例：小（01–04）／大（05–08）", "dataset": "extra", "type": "table"},
    ]

    return Report(
        datasets={"shape_u": shape_u, "tests": tests_df, "shape_o": shape_o, "recent_balls": recent_balls,
                  **zone_ds, "strip": strip_df, "extra": extra_df, "extra_num": extra_num},
        charts=charts,
        description=desc,
    )
