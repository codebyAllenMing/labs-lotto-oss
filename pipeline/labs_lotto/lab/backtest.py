"""選號型策略的回測：策略 vs 電腦隨機選號 vs 理論機率。

每一期只給策略「這一期之前」的資料，選 1 注，對照實際開獎算中幾個、幾獎、拿回多少。
電腦隨機選號跑 runs 組（每組也是每期 1 注），用來畫出「純靠運氣」的範圍。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from ..games import Game
from .base import Pick, Report
from .rules import theoretical_probs, tier_lookup_array, tier_names

PickFn = Callable[[pd.DataFrame, Game, dict[str, Any]], Pick]


def _validate(pick: Pick, game: Game, period: int) -> Pick:
    main = sorted(int(n) for n in pick.main)
    if len(set(main)) != 6 or not all(1 <= n <= game.main_max for n in main):
        raise ValueError(f"第 {period} 期：pick.main 必須是 6 個 1–{game.main_max} 的不重複號碼，收到 {pick.main}")
    extra = pick.extra
    if game.extra_zone == "second":
        if extra is None or not 1 <= int(extra) <= game.extra_max:
            raise ValueError(f"第 {period} 期：威力彩要選第二區（1–{game.extra_max}），收到 {extra}")
        extra = int(extra)
    else:
        extra = None
    return Pick(main, extra)


def run_backtest(
    game: Game,
    history: pd.DataFrame,
    pick_fn: PickFn,
    params: dict[str, Any],
    prizes: dict[tuple[int, int], int],
    runs: int = 100,
    seed: int = 20260101,
    min_history: int = 100,
) -> Report:
    if len(history) <= min_history:
        raise ValueError(f"資料只有 {len(history)} 期，不夠 min_history={min_history}")
    target = history.iloc[min_history:].reset_index(drop=True)
    P = len(target)
    N = game.main_max
    lut = tier_lookup_array(game.code)
    names = tier_names(game.code)
    max_tier = max(names)

    actual_mask = np.zeros((P, N + 1), dtype=bool)
    for i, nums in enumerate(target["numbers"]):
        actual_mask[i, nums] = True
    actual_extra = target["extra"].to_numpy()

    # 較晚才新增的獎項：之前的期別不算
    tier_valid = np.ones((P, max_tier + 1), dtype=bool)
    dates = pd.to_datetime(target["draw_date"]).dt.date.to_numpy()
    for t, since in game.tier_since.items():
        tier_valid[:, t] = dates >= since
    tier_valid[:, 0] = False

    prize_mat = np.zeros((P, max_tier + 1), dtype=np.int64)
    for i, period in enumerate(target["period"]):
        for t in range(1, max_tier + 1):
            prize_mat[i, t] = prizes.get((int(period), t), 0)

    def score(main_hits: np.ndarray, extra_hit: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        tiers = lut[main_hits, extra_hit.astype(np.int8)]
        rows = np.broadcast_to(np.arange(P), tiers.shape)
        tiers = np.where(tier_valid[rows, tiers], tiers, 0)
        return tiers, prize_mat[rows, tiers]

    # ---- 策略 ----
    picks = []
    for i in range(P):
        idx = min_history + i
        picks.append(_validate(pick_fn(history.iloc[:idx], game, params), game, int(history["period"].iat[idx])))
    s_main = np.array([p.main for p in picks])                      # (P, 6)
    s_hits = actual_mask[np.arange(P)[:, None], s_main].sum(1)
    if game.extra_zone == "second":
        s_extra_hit = np.array([p.extra for p in picks]) == actual_extra
    else:
        s_extra_hit = (s_main == actual_extra[:, None]).any(1)
    s_tier, s_pay = score(s_hits, s_extra_hit)

    # ---- 電腦隨機選號 ----
    # 每批 100 組，避免一次產生 (runs, P, N) 的大陣列（1000 組約 1.5GB）
    rng = np.random.default_rng(seed)
    hits_parts, tier_parts, pay_parts = [], [], []
    for start in range(0, runs, 100):
        n = min(100, runs - start)
        r_main = rng.random((n, P, N)).argsort(axis=2)[:, :, :6] + 1  # (n, P, 6)
        h = actual_mask[np.arange(P)[None, :, None], r_main].sum(2)
        if game.extra_zone == "second":
            e = rng.integers(1, game.extra_max + 1, (n, P)) == actual_extra[None, :]
        else:
            e = (r_main == actual_extra[None, :, None]).any(2)
        t, pay = score(h, e)
        hits_parts.append(h.astype(np.int8)); tier_parts.append(t.astype(np.int8)); pay_parts.append(pay)
        del r_main
    r_hits = np.concatenate(hits_parts)
    r_tier = np.concatenate(tier_parts)
    r_pay = np.concatenate(pay_parts)

    price = game.price
    cost = price * np.arange(1, P + 1)
    s_cum = np.cumsum(s_pay) - cost
    r_cum = np.cumsum(r_pay, axis=1) - cost[None, :]
    q05, q50, q95 = np.percentile(r_cum, [5, 50, 95], axis=0)

    fmt = lambda nums: " ".join(f"{n:02d}" for n in nums)
    picks_df = pd.DataFrame({
        "period": target["period"], "draw_date": target["draw_date"],
        "pick": [fmt(p.main) for p in picks],
        "pick_extra": [p.extra for p in picks] if game.extra_zone == "second" else None,
        "actual": [fmt(n) for n in target["numbers"]], "actual_extra": actual_extra,
        "main_hits": s_hits, "extra_hit": s_extra_hit, "tier": s_tier, "payout": s_pay, "cum_pnl": s_cum,
    })
    if game.extra_zone != "second":
        picks_df = picks_df.drop(columns="pick_extra")

    pnl_df = pd.DataFrame({
        "period": target["period"], "draw_date": target["draw_date"],
        "strategy": s_cum, "random_p05": q05.round(), "random_median": q50.round(),
        "random_band": (q95 - q05).round(), "random_p95": q95.round(),
    })

    theo = theoretical_probs(game.code)
    tier_rows = []
    for t in range(1, max_tier + 1):
        valid_n = int(tier_valid[:, t].sum())
        r_counts = (r_tier == t).sum(1)
        tier_rows.append({
            "tier": t, "name": names[t],
            "theoretical_prob": theo[t],
            "theoretical_count": round(theo[t] * valid_n, 3),
            "random_mean": round(float(r_counts.mean()), 3),
            "random_p05": round(float(np.percentile(r_counts, 5)), 1),
            "random_p95": round(float(np.percentile(r_counts, 95)), 1),
            "strategy": int((s_tier == t).sum()),
        })
    tiers_df = pd.DataFrame(tier_rows)

    from math import comb
    pool_other = N - 6
    hits_rows = []
    for m in range(7):
        theo_m = comb(6, m) * comb(pool_other, 6 - m) / comb(N, 6)
        r_counts = (r_hits == m).sum(1)
        hits_rows.append({
            "main_hits": m, "theoretical": round(theo_m * P, 3),
            "random_mean": round(float(r_counts.mean()), 3), "strategy": int((s_hits == m).sum()),
        })
    hits_df = pd.DataFrame(hits_rows)

    def overview_row(metric, s_val, r_vals):
        # 中位數代表一般情況；平均容易被一兩組中大獎的隨機結果拉高（網站首頁顯示中位數）
        return {"metric": metric, "strategy": float(s_val), "random_mean": float(np.mean(r_vals)),
                "random_median": float(np.median(r_vals)),
                "random_p05": float(np.percentile(r_vals, 5)), "random_p95": float(np.percentile(r_vals, 95))}

    total_cost = price * P
    r_total = r_pay.sum(1)
    # 固定獎回收率：只算固定獎項（floating_tiers 以外）拿回的獎金 ÷ 花費；浮動獎項太稀有，一筆就能左右報酬率
    is_fixed = np.zeros(max_tier + 1, dtype=bool)
    is_fixed[[t for t in names if t not in game.floating_tiers]] = True
    s_fixed = np.where(is_fixed[s_tier], s_pay, 0).sum()
    r_fixed = np.where(is_fixed[r_tier], r_pay, 0).sum(1)
    overview_df = pd.DataFrame([
        overview_row("期數", P, [P]),
        overview_row("花費（元）", total_cost, [total_cost]),
        overview_row("拿回（元）", s_pay.sum(), r_total),
        overview_row("損益（元）", s_pay.sum() - total_cost, r_total - total_cost),
        overview_row("報酬率（%）", 100 * (s_pay.sum() - total_cost) / total_cost, 100 * (r_total - total_cost) / total_cost),
        overview_row("有中任何獎的期數比例（%）", 100 * (s_tier > 0).mean(), 100 * (r_tier > 0).mean(1)),
        overview_row("固定獎回收率（%）", 100 * s_fixed / total_cost, 100 * r_fixed / total_cost),
    ]).round(3)

    # 重點：用固定獎回收率（不受一次大獎左右）和隨機 5%–95% 比
    s_fixed_pct = 100 * s_fixed / total_cost
    f05, f95 = np.percentile(100 * r_fixed / total_cost, [5, 95])
    if s_fixed_pct > f95:
        lead = ("這段回測裡，這個方法的固定獎回收率高於九成五的電腦亂選；但多試幾個方法總會有一個這樣，"
                "不代表以後也會。")
    elif s_fixed_pct < f05:
        lead = "這段回測裡，這個方法的固定獎回收率低於九成五的電腦亂選；開獎為隨機，這通常只是運氣差。"
    else:
        lead = "這個方法和電腦亂選沒有差別：固定獎回收率落在亂選的一般範圍內。"
    description = (
        f"{lead}\n\n"
        f"・固定獎回收率：這個方法 {s_fixed_pct:.1f}%，電腦亂選 5%–95% 是 {f05:.1f}%–{f95:.1f}%\n"
        f"・回測 {P} 期（從第 {int(target['period'].iat[0])} 期起），每期只用之前的資料選 1 注，每注 {price} 元\n"
        f"・電腦隨機選號 {runs} 組（seed={seed}）\n\n"
        "固定獎回收率只算固定獎項，頭獎這類浮動大獎太稀有，一筆就能左右結果。\n\n"
        "開獎為隨機，統計不能預測中獎。"
    )

    charts = [
        {"title": "總覽：策略 vs 電腦隨機選號", "dataset": "overview", "type": "table"},
        {
            "title": "累積損益（每期 1 注）", "dataset": "pnl",
            "option": {
                "tooltip": {"trigger": "axis"},
                "legend": {"data": ["策略", "隨機中位數", "隨機 5%–95%"]},
                "xAxis": {"type": "category"}, "yAxis": {"type": "value", "name": "元"},
                "dataZoom": [{"type": "inside"}, {"type": "slider"}],
                "series": [
                    {"name": "隨機下緣", "type": "line", "stack": "band", "symbol": "none",
                     "lineStyle": {"opacity": 0}, "encode": {"x": "period", "y": "random_p05"}, "tooltip": {"show": False}},
                    {"name": "隨機 5%–95%", "type": "line", "stack": "band", "symbol": "none",
                     "lineStyle": {"opacity": 0}, "areaStyle": {"opacity": 0.25}, "encode": {"x": "period", "y": "random_band"}},
                    {"name": "隨機中位數", "type": "line", "symbol": "none", "lineStyle": {"type": "dashed"},
                     "encode": {"x": "period", "y": "random_median"}},
                    {"name": "策略", "type": "line", "symbol": "none", "encode": {"x": "period", "y": "strategy"}},
                ],
            },
        },
        {
            "title": "各獎項中獎次數：理論期望 vs 隨機 vs 策略", "dataset": "tiers",
            "option": {
                "tooltip": {"trigger": "axis"}, "legend": {},
                "xAxis": {"type": "category"}, "yAxis": {"type": "log", "name": "次數（對數）"},
                "series": [
                    {"name": "理論期望", "type": "bar", "encode": {"x": "name", "y": "theoretical_count"}},
                    {"name": "隨機平均", "type": "bar", "encode": {"x": "name", "y": "random_mean"}},
                    {"name": "策略", "type": "bar", "encode": {"x": "name", "y": "strategy"}},
                ],
            },
        },
        {
            "title": "第一區中幾個號碼的分布", "dataset": "hits",
            "option": {
                "tooltip": {"trigger": "axis"}, "legend": {},
                "xAxis": {"type": "category", "name": "中幾個"}, "yAxis": {"type": "value", "name": "期數"},
                "series": [
                    {"name": "理論期望", "type": "bar", "encode": {"x": "main_hits", "y": "theoretical"}},
                    {"name": "隨機平均", "type": "bar", "encode": {"x": "main_hits", "y": "random_mean"}},
                    {"name": "策略", "type": "bar", "encode": {"x": "main_hits", "y": "strategy"}},
                ],
            },
        },
        {"title": "每期選號明細", "dataset": "picks", "type": "table"},
    ]
    return Report(
        datasets={"overview": overview_df, "pnl": pnl_df, "tiers": tiers_df, "hits": hits_df, "picks": picks_df},
        charts=charts,
        description=description,
    )
