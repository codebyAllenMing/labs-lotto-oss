from datetime import date, timedelta

import pytest

from conftest import make_item
from labs_lotto import ingest
from labs_lotto.games import GAMES
from labs_lotto.lab import runner

PICK_SRC = '''
from labs_lotto.lab.base import Pick
META = {"title": "固定號", "games": ["super638"]}
PARAMS = {"window": 10, "ratio": 0.5, "flag": False, "label": "x"}
SEEN = []
def pick(history, game, params):
    SEEN.append(dict(params))
    return Pick([1, 2, 3, 4, 5, 6], 1)
'''

BUILD_SRC = '''
import pandas as pd
from labs_lotto.lab.base import Report
META = {"title": "自由", "games": ["super638", "lotto649"]}
def build(ctx):
    return Report(datasets={"n": pd.DataFrame({"periods": [len(ctx.history)], "as_of": [ctx.as_of]})},
                  charts=[{"title": "n", "dataset": "n", "type": "table"}])
'''


@pytest.fixture
def sdir(tmp_path, monkeypatch):
    d = tmp_path / "strategies"
    d.mkdir()
    (d / "fixed.py").write_text(PICK_SRC)
    (d / "free.py").write_text(BUILD_SRC)
    (d / "_helper.py").write_text("X = 1\n")
    (d / "empty.py").write_text("META = {}\n")
    (d / "bad_build.py").write_text("def build(ctx):\n    return 1\n")
    (d / "notes.md").write_text("ignore\n")
    monkeypatch.setattr(runner, "STRATEGIES_DIR", d)
    return d


def test_discover_and_load(sdir):
    names = [p.stem for p in runner.discover()]
    assert names == ["bad_build", "empty", "fixed", "free"]       # 排序、略過 _ 開頭與非 .py
    st = runner.load("fixed")
    assert st.kind == "backtest" and st.meta["title"] == "固定號"
    assert st.defaults == {"window": 10, "ratio": 0.5, "flag": False, "label": "x"}
    st.defaults["window"] = 999                                    # defaults 是複本
    assert runner.load("fixed.py").defaults["window"] == 10
    assert runner.load("free").kind == "build"
    with pytest.raises(TypeError):
        runner.load("empty").kind
    with pytest.raises(FileNotFoundError, match="fixed"):
        runner.load("nope")


@pytest.mark.parametrize("value,like,expected", [
    ("50", 10, 50), ("0.25", 0.5, 0.25), ("true", False, True), ("yes", False, True),
    ("0", True, False), ("abc", "x", "abc"), ("7", "7", "7"),
])
def test_coerce(value, like, expected):
    got = runner.coerce(value, like)
    assert got == expected and type(got) is type(expected)


def _seed(conn, game, n):
    start = date(2025, 1, 2)
    items = []
    for i in range(n):
        main = sorted({(i * 7 + k * 5) % GAMES[game].main_max + 1 for k in range(6)})
        while len(main) < 6:
            main = sorted(set(main) | {max(main) % GAMES[game].main_max + 1})
        extra = (i % GAMES[game].extra_max) + 1
        if game == "lotto649":
            extra = next(x for x in range(1, 50) if x not in main)
        items.append(make_item(game, 114000001 + i, start + timedelta(days=3 * i), main=main, extra=extra))
    ingest.upsert(conn, [ingest.parse(GAMES[game], it) for it in items])


def test_run_pick_strategy_with_overrides(sdir, report_conn):
    _seed(report_conn, "super638", 30)
    slug, tables, elapsed = runner.run(report_conn, "fixed", "super638",
                                       {"window": "5", "ratio": "0.1", "flag": "1", "min_history": "10"}, runs=3)
    meta = report_conn.execute("SELECT params, kind, as_of_period, title FROM report.meta WHERE slug=%s", (slug,)).fetchone()
    params, kind, as_of, title = meta
    assert kind == "backtest" and as_of == 114000030
    assert params == {"window": 5, "ratio": 0.1, "flag": True, "label": "x", "min_history": 10, "runs": 3, "seed": 20260101}
    assert slug.startswith("fixed_s638_114000030")
    assert len(tables) == 5
    assert "固定號" in title and "威力彩" in title
    n = report_conn.execute(f'SELECT count(*) FROM report."{slug}__picks"').fetchone()[0]
    assert n == 20


def test_run_as_of_limits_history(sdir, report_conn):
    _seed(report_conn, "lotto649", 25)
    slug, _, _ = runner.run(report_conn, "free", "lotto649", {}, as_of=114000010)
    row = report_conn.execute(f'SELECT periods, as_of FROM report."{slug}__n"').fetchone()
    assert row == (10, 114000010)


def test_run_unsupported_game(sdir, report_conn):
    with pytest.raises(ValueError, match="只支援"):
        runner.run(report_conn, "fixed", "lotto649", {})


def test_run_build_must_return_report(sdir, report_conn):
    _seed(report_conn, "super638", 5)
    with pytest.raises(TypeError, match="Report"):
        runner.run(report_conn, "bad_build", "super638", {})


def test_run_no_data(sdir, report_conn):
    with pytest.raises(RuntimeError, match="backfill"):
        runner.run(report_conn, "free", "super638", {})


def test_strategy_seed_does_not_collide_with_backtest_seed(sdir, report_conn):
    """-p seed=5 是策略自己的種子：改名成 pick_seed 交給策略，回測的 seed 和預設版的 slug 都不受影響。"""
    (sdir / "seeded.py").write_text(
        "from labs_lotto.lab.base import Pick\n"
        "PARAMS = {}\n"
        "def pick(history, game, params):\n"
        "    return Pick([1, 2, 3, 4, 5, 6 + int(params.get('pick_seed', 0))], 1)\n")
    _seed(report_conn, "super638", 30)
    base, _, _ = runner.run(report_conn, "seeded", "super638", {"min_history": "10"}, runs=3)
    slug, _, _ = runner.run(report_conn, "seeded", "super638", {"min_history": "10", "seed": "5"}, runs=3)
    assert base == "seeded_s638_114000030_min_history10_runs3"
    assert slug != base                                           # 不會蓋掉預設版
    params = report_conn.execute("SELECT params FROM report.meta WHERE slug=%s", (slug,)).fetchone()[0]
    assert params["seed"] == 20260101 and params["pick_seed"] == 5
    base_params = report_conn.execute("SELECT params FROM report.meta WHERE slug=%s", (base,)).fetchone()[0]
    assert "pick_seed" not in base_params                         # 預設版的參數記錄（系列）和以前一樣
    nums = report_conn.execute(f'SELECT DISTINCT pick FROM report."{slug}__picks"').fetchall()
    assert len(nums) == 1 and nums[0][0].endswith("11")           # 策略真的拿到 5
    assert runner.strategy_overrides("backtest", {"seed": "5", "runs": "2", "window": "3"}) == \
        {"pick_seed": "5", "pick_runs": "2", "window": "3"}
    assert runner.strategy_overrides("build", {"seed": "5"}) == {"seed": "5"}   # 自由型沒有回測，不改名


def test_pick_strategy_cannot_declare_backtest_keys(sdir, report_conn):
    (sdir / "clash.py").write_text(PICK_SRC.replace('PARAMS = {"window": 10', 'PARAMS = {"seed": 0, "window": 10'))
    _seed(report_conn, "super638", 5)
    with pytest.raises(ValueError, match="pick_seed"):
        runner.run(report_conn, "clash", "super638", {})
