"""report_plan.toml：狀態、每期重跑、發布、舊版從 D1 移除（Postgres 保留凍結）。"""

from datetime import date, timedelta

import pytest

from conftest import make_item
from labs_lotto import ingest
from labs_lotto.games import GAMES
from labs_lotto.lab import plan, runner
from test_d1_publish import FakeBackend

PICK_SRC = '''
from labs_lotto.lab.base import Pick
META = {"title": "固定號", "games": ["super638"]}
PARAMS = {"window": 10, "min_history": 5}
def pick(history, game, params):
    return Pick([1, 2, 3, 4, 5, 6], 1)
'''

BUILD_SRC = '''
import pandas as pd
from labs_lotto.lab.base import Report
META = {"title": "自由", "games": ["super638"]}
def build(ctx):
    return Report(datasets={"n": pd.DataFrame({"periods": [len(ctx.history)]})},
                  charts=[{"title": "n", "dataset": "n", "type": "table"}])
'''

# stage 2：數同一期有幾份回測（驗證 stage 1 先跑完）
RANK_SRC = '''
import pandas as pd
from labs_lotto.lab.base import Report
META = {"title": "排行", "games": ["super638"]}
def build(ctx):
    n = ctx.conn.execute("SELECT count(*) FROM report.meta WHERE kind='backtest' AND as_of_period=%s", (ctx.as_of,)).fetchone()[0]
    return Report(datasets={"n": pd.DataFrame({"backtests": [n]})}, charts=[{"title": "n", "dataset": "n", "type": "table"}])
'''

PLAN = '''
[[report]]
strategy = "rank"
stage = 2
games = ["super638"]

[[report]]
strategy = "fixed"
params = { window = 5 }
games = ["super638"]

[[report]]
strategy = "free"
games = ["super638"]
'''


@pytest.fixture
def setup(tmp_path, monkeypatch, report_conn):
    d = tmp_path / "strategies"
    d.mkdir()
    (d / "fixed.py").write_text(PICK_SRC)
    (d / "free.py").write_text(BUILD_SRC)
    (d / "rank.py").write_text(RANK_SRC)
    monkeypatch.setattr(runner, "STRATEGIES_DIR", d)
    monkeypatch.setattr(plan, "RUNS", 3)
    p = tmp_path / "plan.toml"
    p.write_text(PLAN)
    report_conn.execute("ALTER TABLE report.meta ADD COLUMN IF NOT EXISTS retired_at timestamptz")
    report_conn.commit()
    return report_conn, plan.load_plan(p)


def _seed(conn, start_i, n):
    items = []
    for i in range(start_i, start_i + n):
        main = sorted({(i * 7 + k * 5) % 38 + 1 for k in range(6)})
        while len(main) < 6:
            main = sorted(set(main) | {max(main) % 38 + 1})
        items.append(make_item("super638", 114000001 + i, date(2025, 1, 2) + timedelta(days=3 * i), main=main, extra=i % 8 + 1))
    ingest.upsert(conn, [ingest.parse(GAMES["super638"], it) for it in items])


def test_load_plan_filters_games(tmp_path):
    p = tmp_path / "p.toml"
    p.write_text('[[report]]\nstrategy = "a"\n\n[[report]]\nstrategy = "b"\ngames = ["lotto649"]\nstage = 2\n')
    items = plan.load_plan(p)
    assert [(i.strategy, i.game, i.stage) for i in items] == [("a", "super638", 1), ("a", "lotto649", 1), ("b", "lotto649", 2)]
    assert [i.strategy for i in plan.load_plan(p, games=["super638"])] == ["a"]


def test_status_before_and_refresh_runs_stage_order(setup):
    conn, items = setup
    _seed(conn, 0, 12)
    st = plan.status(conn, items)
    assert all(s.as_of is None and s.needs_run for s in st)

    be = FakeBackend()
    res = plan.refresh(conn, items, be)
    assert not res["failed"]
    assert len(res["ran"]) == 3 and len(res["published"]) == 3 and res["retired"] == []
    # stage 2 的排行在回測之後才跑，看得到同一期的 1 份回測
    rank_slug = next(s for _, _, s in res["ran"] if s.startswith("rank_"))
    assert conn.execute(f'SELECT backtests FROM report."{rank_slug}__n"').fetchone()[0] == 1
    st = plan.status(conn, items)
    assert all(s.as_of == 114000012 and s.published_at is not None and s.behind == 0 and not s.needs_run for s in st)
    assert {r["slug"] for r in be.query("SELECT slug FROM reports")} == {s.slug for s in st}


def test_new_draw_reruns_and_retires_old_versions(setup):
    conn, items = setup
    _seed(conn, 0, 12)
    be = FakeBackend()
    plan.refresh(conn, items, be)
    old = {s.slug for s in plan.status(conn, items)}

    _seed(conn, 12, 2)
    st = plan.status(conn, items)
    assert all(s.behind == 2 and s.needs_run for s in st)

    res = plan.refresh(conn, items, be)
    assert not res["failed"] and len(res["ran"]) == 3 and set(res["retired"]) == old
    new = {s.slug for s in plan.status(conn, items)}
    assert new.isdisjoint(old)
    # D1 只剩新版；Postgres 的舊版還在、仍是已發布（凍結），只多了 retired_at
    assert {r["slug"] for r in be.query("SELECT slug FROM reports")} == new
    assert be.query("SELECT count(*) n FROM report_datasets WHERE slug IN (%s)" % ",".join("?" * len(old)), list(old))[0]["n"] == 0
    rows = conn.execute("SELECT published_at, retired_at FROM report.meta WHERE slug = ANY(%s)", (list(old),)).fetchall()
    assert len(rows) == 3 and all(p is not None and r is not None for p, r in rows)

    # 再跑一次：都是最新，什麼都不做
    res = plan.refresh(conn, items, be)
    assert res == {"ran": [], "published": [], "retired": [], "failed": []}


def test_dry_run_and_no_backend(setup):
    conn, items = setup
    _seed(conn, 0, 10)
    res = plan.refresh(conn, items, None, dry_run=True)
    assert len(res["ran"]) == 3
    assert conn.execute("SELECT count(*) FROM report.meta").fetchone()[0] == 0
    # 沒有 backend：只重跑不發布；之後有 backend 再跑會補發布
    res = plan.refresh(conn, items, None)
    assert len(res["ran"]) == 3 and res["published"] == []
    st = plan.status(conn, items)
    assert all(s.needs_publish for s in st)
    res = plan.refresh(conn, items, FakeBackend())
    assert res["ran"] == [] and len(res["published"]) == 3


def test_params_must_match_series(setup):
    conn, items = setup
    _seed(conn, 0, 10)
    # 同一個策略、不同參數（window=7）不算這個系列
    runner.run(conn, "fixed", "super638", {"window": "7"}, runs=3)
    st = {s.item.strategy: s for s in plan.status(conn, items)}
    assert st["fixed"].as_of is None
    runner.run(conn, "fixed", "super638", {"window": "5"}, runs=3)
    assert plan.status(conn, items)[1].as_of == 114000010


def test_missing_strategy_is_reported(setup, tmp_path):
    conn, _ = setup
    p = tmp_path / "bad.toml"
    p.write_text('[[report]]\nstrategy = "nope"\ngames = ["super638"]\n')
    _seed(conn, 0, 10)
    res = plan.refresh(conn, plan.load_plan(p), FakeBackend())
    assert len(res["failed"]) == 1 and "nope" in res["failed"][0][2]


def test_update_hook_refreshes_all_games(monkeypatch, db_url):
    """每次 update 都檢查所有彩種：上一次排程上傳失敗的，下一次排程自動補。"""
    from labs_lotto import cli, d1
    calls = []
    monkeypatch.setattr(plan, "refresh", lambda conn, items, backend, dry_run=False: calls.append(
        (sorted({i.game for i in items}), backend)) or {"ran": [], "published": [], "retired": [], "failed": []})
    monkeypatch.setattr(d1, "get_backend", lambda t: f"backend:{t}")

    monkeypatch.setattr(d1, "remote_configured", lambda: False)
    assert cli._refresh_after_update({"lotto649"}) == []   # 沒有 cloudflare.env：不做
    assert calls == []

    monkeypatch.setattr(d1, "remote_configured", lambda: True)
    assert cli._refresh_after_update(set()) == []          # 沒有新期別也檢查（補上次失敗的）
    assert calls == [(["lotto649", "super638"], "backend:remote")]

    monkeypatch.setattr(plan, "refresh", lambda *a, **k: {"ran": [], "published": [], "retired": [], "failed": [
        ("unpopular_high", "lotto649", "上傳網站失敗（連線中斷（RemoteProtocolError）），試了 9 次", "冷門大號")]})
    assert cli._refresh_after_update(set()) == [
        "報表失敗：大樂透 冷門大號（上傳網站失敗（連線中斷（RemoteProtocolError）），試了 9 次）"]

    monkeypatch.setattr(plan, "refresh", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert cli._refresh_after_update({"super638"})         # 失敗只記 log、回傳問題，不丟例外


def test_site_down_stops_publishing_but_keeps_running(setup, monkeypatch):
    """上傳重試到底仍失敗：其餘報表照跑但不發布，留給下次補發。"""
    import httpx
    from labs_lotto import d1
    conn, items = setup
    _seed(conn, 0, 10)
    monkeypatch.setattr(d1.time, "sleep", lambda s: None)

    class Down(FakeBackend):
        calls = 0

        def execute(self, statements):
            Down.calls += 1
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.")

    res = plan.refresh(conn, items, Down())
    assert len(res["ran"]) == len(items) and not res["published"]
    assert len(res["failed"]) == len(items)
    assert "試了 9 次" in res["failed"][0][2] and all("沒有發布" in f[2] for f in res["failed"][1:])
    assert Down.calls == 9                                   # 只有第一份重試，之後不再浪費時間
    st = plan.status(conn, items)
    assert all(s.needs_publish or s.needs_run for s in st)   # 下次 refresh 會補（重跑或補發）


BUILD_SPLIT_SRC = '''
import pandas as pd
from labs_lotto.lab.base import Report
META = {"title": "自由", "games": ["super638"], "private_datasets": ["next"]}
def build(ctx):
    return Report(datasets={"n": pd.DataFrame({"periods": [len(ctx.history)]}), "next": pd.DataFrame({"x": [1]})},
                  charts=[{"title": "n", "dataset": "n", "type": "table"}, {"title": "x", "dataset": "next", "type": "table"}])
'''


def test_rerun_current_versions_and_force_publish(setup, tmp_path):
    """策略改了 dataset 切法：lab rerun 用同參數、同截至期別重跑同一個 slug，強制發布；local 不改 published_at。"""
    conn, items = setup
    _seed(conn, 0, 12)
    remote = FakeBackend()
    plan.refresh(conn, items, remote)
    _seed(conn, 12, 1)
    plan.refresh(conn, items, remote)                 # 舊版 retired
    free = plan.current_slugs(conn, "free")
    assert len(free) == 1 and free[0].endswith("114000013")
    slug = free[0]
    published = conn.execute("SELECT published_at FROM report.meta WHERE slug = %s", (slug,)).fetchone()[0]

    (tmp_path / "strategies" / "free.py").write_text(BUILD_SPLIT_SRC)
    local = FakeBackend()
    local.name = "local"
    info = plan.rerun(conn, slug, local)
    assert info["published"] == "local" and info["private"] == ["next"]
    got = {r["name"]: r["private"] for r in local.query("SELECT name, private FROM report_datasets WHERE slug = ?", [slug])}
    assert got == {"n": 0, "next": 1}
    row = conn.execute("SELECT published_at, private_datasets, retired_at FROM report.meta WHERE slug = %s", (slug,)).fetchone()
    assert row == (published, ["next"], None)          # remote 上仍是原本那一版，published_at 不動

    info = plan.rerun(conn, slug, remote)              # 已發布也覆蓋（force）
    assert info["published"] == "remote"
    assert conn.execute("SELECT published_at FROM report.meta WHERE slug = %s", (slug,)).fetchone()[0] > published
    assert {r["name"] for r in remote.query("SELECT name FROM report_datasets WHERE slug = ? AND private = 1", [slug])} == {"next"}

    # 選號型（非預設參數、runs）也算得出同一個 slug；不發布
    fixed = plan.current_slugs(conn, "fixed")[0]
    assert plan.rerun(conn, fixed)["published"] is None
    # 已被新版取代的不發布到 remote
    old = conn.execute("SELECT slug FROM report.meta WHERE source = 'strategies/free.py' AND retired_at IS NOT NULL").fetchone()[0]
    with pytest.raises(ValueError, match="取代"):
        plan.rerun(conn, old, remote)
    # 參數對不上（slug 不同）就在執行前停下
    conn.execute("UPDATE report.meta SET params = '{\"x\": 1}' WHERE slug = %s", (slug,))
    conn.commit()
    with pytest.raises(ValueError, match="slug"):
        plan.rerun(conn, slug)
