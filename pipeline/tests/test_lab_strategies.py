"""strategies/ 裡的範例策略：用合成資料跑一遍。"""

import os
import time

import pytest

from conftest import flat_prizes, make_history
from labs_lotto.games import LOTTO649, SUPER638
from labs_lotto.lab import runner
from labs_lotto.lab.backtest import run_backtest
from labs_lotto.lab.base import Context, Report, main_counts, main_gaps, top


@pytest.mark.parametrize("name", ["hot_numbers", "cold_numbers"])
@pytest.mark.parametrize("game", [SUPER638, LOTTO649])
def test_pick_strategies_backtest(name, game):
    st = runner.load(name)
    assert st.kind == "backtest"
    h = make_history(game, 160, seed=3)
    r = run_backtest(game, h, st.module.pick, st.defaults, flat_prizes(h, 10), runs=5, min_history=100)
    assert len(r.datasets["picks"]) == 60


def test_hot_numbers_picks_most_frequent():
    st = runner.load("hot_numbers")
    h = make_history(SUPER638, 120, seed=5)
    p = st.module.pick(h, SUPER638, {"window": 100})
    c = main_counts(h, 100)
    assert p.main == top(c, 6, range(1, 39))
    assert min(c[n] for n in p.main) >= max(c[n] for n in range(1, 39) if n not in p.main)
    assert 1 <= p.extra <= 8


def test_cold_numbers_picks_largest_gaps():
    st = runner.load("cold_numbers")
    h = make_history(LOTTO649, 120, seed=6)
    p = st.module.pick(h, LOTTO649, {})
    g = main_gaps(h, 49)
    assert min(g[n] for n in p.main) >= max(g[n] for n in range(1, 50) if n not in p.main)
    assert p.extra is None


def test_main_gaps_never_drawn():
    h = make_history(SUPER638, 3)
    g = main_gaps(h, 38)
    last = h["numbers"].iloc[-1]
    assert all(g[n] == 0 for n in last)
    never = set(range(1, 39)) - {n for nums in h["numbers"] for n in nums}
    assert all(g[n] == 3 for n in never)


def test_sum_distribution_super638():
    st = runner.load("sum_distribution")
    h = make_history(SUPER638, 200, seed=8)
    t0 = time.monotonic()
    r = st.module.build(Context(None, SUPER638, {}, h, int(h["period"].iat[-1])))
    elapsed = time.monotonic() - t0
    assert isinstance(r, Report)
    df = r.datasets["dist"]
    assert df["sum"].min() == 21 and df["sum"].max() == 6 * 38 - 15
    assert df["observed"].sum() == 200
    assert df["expected"].sum() == pytest.approx(200, abs=0.01)
    print(f"sum_distribution super638: {elapsed:.1f}s")


@pytest.mark.skipif(not os.environ.get("RUN_SLOW"), reason="大樂透 C(49,6) 約 1398 萬組，較慢；設 RUN_SLOW=1 才跑")
def test_sum_distribution_lotto649_slow():
    st = runner.load("sum_distribution")
    h = make_history(LOTTO649, 100)
    r = st.module.build(Context(None, LOTTO649, {}, h, int(h["period"].iat[-1])))
    df = r.datasets["dist"]
    assert df["sum"].max() == 6 * 49 - 15 and df["observed"].sum() == 100


RANDOM_PICKERS = ["balanced_shape", "no_consecutive", "sum_center", "zone_spread"]


@pytest.mark.parametrize("game", [SUPER638, LOTTO649])
def test_random_strategies_use_independent_streams(game):
    """四支隨機型策略以前共用同一串亂數，常常選出同一組；種子混入策略名稱後應該彼此獨立。"""
    import itertools
    h = make_history(game, 400, seed=11)
    mods = {n: runner.load(n) for n in RANDOM_PICKERS}
    picks = {n: [tuple(st.module.pick(h.iloc[:t], game, st.defaults).main) for t in range(100, 400)]
             for n, st in mods.items()}
    for a, b in itertools.combinations(RANDOM_PICKERS, 2):
        same = sum(x == y for x, y in zip(picks[a], picks[b]))
        assert same == 0, f"{a} 和 {b} 有 {same} 期選號相同"
    # 可重現：同樣的資料、同樣的 pick_seed，結果相同；換 pick_seed 就換一批
    st = mods["sum_center"]
    p0 = st.module.pick(h.iloc[:200], game, st.defaults)
    assert st.module.pick(h.iloc[:200], game, st.defaults) == p0
    others = [st.module.pick(h.iloc[:t], game, st.defaults | {"pick_seed": 5}).main for t in range(100, 130)]
    assert others != [st.module.pick(h.iloc[:t], game, st.defaults).main for t in range(100, 130)]


def test_random_strategies_keep_series_params():
    """改名 pick_seed 後，預設參數記錄和以前一樣（plan 的系列比對、slug 都不變）。"""
    from labs_lotto.lab import plan
    want, kind = plan._full_params(plan.Item("balanced_shape", "lotto649"))
    assert kind == "backtest" and want == {"max_tries": 2000, "runs": 100, "seed": 20260101}
    want, _ = plan._full_params(plan.Item("zone_spread", "super638", {"seed": 5}))
    assert want == {"pick_seed": 5, "runs": 100, "seed": 20260101}


def test_sum_distribution_chi_square():
    mod = runner.load("sum_distribution").module
    exp = [2.0, 3.0, 10.0, 20.0, 30.0, 20.0, 10.0, 3.0, 2.0]
    stat, k, p = mod.chi_square([round(x) for x in exp], exp)
    assert stat == pytest.approx(0) and k == 6 and p > 0.9          # 前兩個、後兩個和值各自併成一組：7 組
    stat, k, p = mod.chi_square([0, 0, 0, 0, 100, 0, 0, 0, 0], exp)
    assert p < 1e-6
    h = make_history(SUPER638, 200, seed=8)
    r = mod.build(Context(None, SUPER638, {}, h, int(h["period"].iat[-1])))
    assert "p = " in r.description and "開獎為隨機，統計不能預測中獎" in r.description


def test_gap_boxplot_current_gap_matches_interval_definition():
    """目前遺漏和間隔同一套算法：上一期剛開出 = 1（連續兩期都開出的間隔也是 1）。"""
    mod = runner.load("gap_boxplot").module
    draws = [[1, 2, 3, 4, 5, 6], [1, 7, 8, 9, 10, 11], [1, 12, 13, 14, 15, 16]]
    df = mod.gap_table(draws, 38, 6 / 38).set_index("號碼")
    assert df.loc[1, "中位數"] == 1 and df.loc[1, "目前遺漏"] == 1
    assert df.loc[7, "目前遺漏"] == 2 and df.loc[2, "目前遺漏"] == 3
    assert df.loc[38, "目前遺漏"] == 4                               # 從沒開過：比總期數多 1
