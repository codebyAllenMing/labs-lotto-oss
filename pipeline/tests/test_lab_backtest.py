from datetime import date

import numpy as np
import pandas as pd
import pytest

from conftest import flat_prizes, make_history, others
from labs_lotto.games import LOTTO649, SUPER638
from labs_lotto.lab.backtest import run_backtest
from labs_lotto.lab.base import Pick


def _oracle(full, seen):
    """偷看 full 裡的下一期；同時檢查框架給的 history 沒有包含被回測的那一期。"""
    def pick(history, game, params):
        i = len(history)
        assert history["period"].iloc[-1] == full["period"].iat[i - 1]
        assert history["period"].max() < full["period"].iat[i]
        seen.append(int(full["period"].iat[i]))
        row = full.iloc[i]
        return Pick(list(row["numbers"]), int(row["extra"]) if game.extra_zone == "second" else None)
    return pick


@pytest.mark.parametrize("game", [SUPER638, LOTTO649])
def test_perfect_strategy_all_jackpot_and_no_lookahead(game):
    h = make_history(game, 60)
    seen = []
    prizes = flat_prizes(h, 10)
    r = run_backtest(game, h, _oracle(h, seen), {}, prizes, runs=5, min_history=10)
    picks = r.datasets["picks"]
    assert len(picks) == 50
    assert seen == list(h["period"].iloc[10:])                 # 每期剛好問一次、順序正確
    assert (picks["tier"] == 1).all()
    assert picks["payout"].sum() == 1000 * 50
    tiers = r.datasets["tiers"].set_index("tier")
    assert tiers.loc[1, "strategy"] == 50


def test_pick_history_never_full_length():
    h = make_history(SUPER638, 30)
    def pick(history, game, params):
        assert len(history) < 30
        return Pick([1, 2, 3, 4, 5, 6], 1)
    run_backtest(SUPER638, h, pick, {}, {}, runs=2, min_history=5)


@pytest.mark.parametrize("game,tol", [(SUPER638, 0.05), (LOTTO649, 0.05)])
def test_random_baseline_matches_theory(game, tol):
    h = make_history(game, 2100, seed=7)
    r = run_backtest(game, h, lambda hh, g, p: Pick([1, 2, 3, 4, 5, 6], 1), {}, {}, runs=100, min_history=100)
    hits = r.datasets["hits"].set_index("main_hits")
    for m in (0, 1, 2):
        assert hits.loc[m, "random_mean"] == pytest.approx(hits.loc[m, "theoretical"], rel=tol)
    assert hits.loc[3, "random_mean"] == pytest.approx(hits.loc[3, "theoretical"], rel=0.1)
    tiers = r.datasets["tiers"].set_index("tier")
    normal = 10 if game is SUPER638 else 8
    assert tiers.loc[normal, "random_mean"] == pytest.approx(tiers.loc[normal, "theoretical_count"], rel=0.1)
    assert hits["random_mean"].sum() == pytest.approx(2000)


def _three_main_no_second(full):
    def pick(history, game, params):
        row = full.iloc[len(history)]
        main = list(row["numbers"])[:3] + others(game, row["numbers"], 3)
        extra = (int(row["extra"]) % game.extra_max) + 1           # 一定不等於實際第二區
        return Pick(main, extra)
    return pick


def test_tier_since_ninth_prize_before_2010_09_not_counted():
    since = SUPER638.tier_since[9]                                 # 2010-09-09（99000072，第一期有玖獎）
    h = make_history(SUPER638, 40, start=date(2010, 8, 1))         # 跨過 since
    r = run_backtest(SUPER638, h, _three_main_no_second(h), {}, flat_prizes(h, 10), runs=3, min_history=5)
    p = r.datasets["picks"]
    p["d"] = pd.to_datetime(p["draw_date"]).dt.date
    before, after = p[p["d"] < since], p[p["d"] >= since]
    assert len(before) and len(after)
    assert (p["main_hits"] == 3).all() and (~p["extra_hit"]).all()
    assert (before["tier"] == 0).all() and (before["payout"] == 0).all()
    assert (after["tier"] == 9).all() and (after["payout"] == 9000).all()
    tiers = r.datasets["tiers"].set_index("tier")
    assert tiers.loc[9, "strategy"] == len(after)
    # 理論期望也只用有玖獎的期數計
    assert tiers.loc[9, "theoretical_count"] == pytest.approx(tiers.loc[9, "theoretical_prob"] * len(after), abs=1e-3)


def _lotto_pick(k_main, with_special):
    def factory(full):
        def pick(history, game, params):
            row = full.iloc[len(history)]
            actual = list(row["numbers"])
            main = actual[:k_main]
            if with_special:
                main.append(int(row["extra"]))
            main += others(game, actual + [int(row["extra"])], 6 - len(main))
            return Pick(main)
        return pick
    return factory


@pytest.mark.parametrize("k,sp,tier", [(5, True, 2), (5, False, 3), (2, True, 7), (3, False, 8), (2, False, 0), (4, True, 4)])
def test_lotto649_special_logic(k, sp, tier):
    h = make_history(LOTTO649, 20)
    r = run_backtest(LOTTO649, h, _lotto_pick(k, sp)(h), {}, flat_prizes(h, 8), runs=2, min_history=5)
    p = r.datasets["picks"]
    assert (p["main_hits"] == k).all()
    assert (p["extra_hit"] == sp).all()
    assert (p["tier"] == tier).all()
    assert "pick_extra" not in p.columns


def test_pnl_cost_and_payout():
    h = make_history(SUPER638, 30)
    prizes = flat_prizes(h, 10, amount=lambda t: 0)
    target = h.iloc[5:]
    # 每期給第 1 期 1 頭獎（其餘 0）：完美策略 → 拿回 sum(頭獎)
    for i, period in enumerate(target["period"]):
        prizes[(int(period), 1)] = 10_000 + i
    seen = []
    r = run_backtest(SUPER638, h, _oracle(h, seen), {}, prizes, runs=2, min_history=5)
    P = len(target)
    pnl = r.datasets["pnl"]
    expected_cum = np.cumsum([10_000 + i for i in range(P)]) - 100 * np.arange(1, P + 1)
    assert list(pnl["strategy"]) == list(expected_cum)
    ov = r.datasets["overview"].set_index("metric")
    assert ov.loc["花費（元）", "strategy"] == 100 * P
    assert ov.loc["拿回（元）", "strategy"] == sum(10_000 + i for i in range(P))
    assert ov.loc["期數", "strategy"] == P


def test_missing_prize_entry_counts_as_zero():
    h = make_history(SUPER638, 20)
    r = run_backtest(SUPER638, h, _oracle(h, []), {}, {}, runs=2, min_history=5)
    assert (r.datasets["picks"]["payout"] == 0).all()
    assert r.datasets["pnl"]["strategy"].iloc[-1] == -100 * 15


@pytest.mark.parametrize("pick,msg", [
    (Pick([1, 1, 2, 3, 4, 5], 1), "不重複"),
    (Pick([1, 2, 3, 4, 5, 39], 1), "1–38"),
    (Pick([1, 2, 3, 4, 5], 1), "6 個"),
    (Pick([1, 2, 3, 4, 5, 6], None), "第二區"),
    (Pick([1, 2, 3, 4, 5, 6], 9), "第二區"),
    (Pick([0, 2, 3, 4, 5, 6], 1), "1–38"),
])
def test_invalid_pick_raises(pick, msg):
    h = make_history(SUPER638, 10)
    with pytest.raises(ValueError, match=msg):
        run_backtest(SUPER638, h, lambda *a: pick, {}, {}, runs=1, min_history=3)


def test_lotto_pick_extra_ignored_and_out_of_range():
    h = make_history(LOTTO649, 10)
    run_backtest(LOTTO649, h, lambda *a: Pick([1, 2, 3, 4, 5, 49], 99), {}, {}, runs=1, min_history=3)
    with pytest.raises(ValueError):
        run_backtest(LOTTO649, h, lambda *a: Pick([1, 2, 3, 4, 5, 50]), {}, {}, runs=1, min_history=3)


def test_not_enough_history():
    h = make_history(SUPER638, 10)
    with pytest.raises(ValueError, match="min_history"):
        run_backtest(SUPER638, h, lambda *a: Pick([1, 2, 3, 4, 5, 6], 1), {}, {}, runs=1, min_history=10)


def test_seed_reproducible():
    h = make_history(SUPER638, 200)
    f = lambda *a: Pick([1, 2, 3, 4, 5, 6], 1)
    a = run_backtest(SUPER638, h, f, {}, flat_prizes(h, 10), runs=20, seed=42, min_history=50)
    b = run_backtest(SUPER638, h, f, {}, flat_prizes(h, 10), runs=20, seed=42, min_history=50)
    c = run_backtest(SUPER638, h, f, {}, flat_prizes(h, 10), runs=20, seed=43, min_history=50)
    for k in a.datasets:
        pd.testing.assert_frame_equal(a.datasets[k], b.datasets[k])
    assert not a.datasets["pnl"]["random_median"].equals(c.datasets["pnl"]["random_median"])


def test_report_shape_and_charts():
    h = make_history(SUPER638, 50)
    r = run_backtest(SUPER638, h, lambda *a: Pick([1, 2, 3, 4, 5, 6], 1), {}, {}, runs=5, min_history=10)
    assert set(r.datasets) == {"overview", "pnl", "tiers", "hits", "picks"}
    for c in r.charts:
        assert c["dataset"] in r.datasets
        if c.get("type") != "table":
            cols = set(r.datasets[c["dataset"]].columns)
            for s in c["option"]["series"]:
                assert set(s["encode"].values()) <= cols, (c["title"], s["encode"])
    pnl = r.datasets["pnl"]
    assert (pnl["random_p05"] + pnl["random_band"] - pnl["random_p95"]).abs().max() <= 1
    assert "開獎為隨機" in r.description
