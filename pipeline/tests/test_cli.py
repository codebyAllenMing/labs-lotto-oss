"""update / backfill 指令：假的 Client、固定時間、lotto_test。"""

import json
from datetime import date, datetime

import pytest
from typer.testing import CliRunner

from labs_lotto import cli, fetch
from labs_lotto.config import TZ
from labs_lotto.fetch import FetchError
from labs_lotto.games import LOTTO649, SUPER638
from labs_lotto.ingest import parse, upsert

from conftest import freeze_now, make_item

runner = CliRunner()
NOV = date(2026, 11, 1)
DEC = date(2026, 12, 1)

# 2026-11-27（週五）22:00：近 7 天應開
#   威力彩（一、四）：11/23、11/26
#   大樂透（二、五）：11/20、11/24、11/27
NOW_FRI = datetime(2026, 11, 27, 22, 0, tzinfo=TZ)
SUPER_DATES = [date(2026, 11, 23), date(2026, 11, 26)]
LOTTO_DATES = [date(2026, 11, 20), date(2026, 11, 24), date(2026, 11, 27)]


def _items(code, dates, start=1):
    return [make_item(code, 115000000 + start + i, d) for i, d in enumerate(dates)]


def _seed(conn, code, dates, start=1):
    game = SUPER638 if code == "super638" else LOTTO649
    upsert(conn, [parse(game, it) for it in _items(code, dates, start)])


def _run(*args):
    return runner.invoke(cli.app, list(args))


@pytest.fixture
def env(conn, tmp_paths, fake_client, monkeypatch):
    freeze_now(monkeypatch, NOW_FRI)
    return {"conn": conn, "tmp": tmp_paths, "fc": fake_client}


def test_update_nothing_missing_no_requests(env):
    _seed(env["conn"], "super638", SUPER_DATES)
    _seed(env["conn"], "lotto649", LOTTO_DATES)
    r = _run("update", "--force")
    assert r.exit_code == 0, r.output
    assert env["fc"]["calls"]() == []
    status = json.loads((env["tmp"] / "status.json").read_text())
    assert status["ok"] is True
    assert status["games"]["super638"]["missing_dates"] == []


def test_update_fetches_only_missing_month(env):
    _seed(env["conn"], "super638", SUPER_DATES[:1])           # 缺 11/26
    _seed(env["conn"], "lotto649", LOTTO_DATES)
    env["fc"]["responses"][("super638", NOV)] = _items("super638", SUPER_DATES)
    r = _run("update", "--force")
    assert r.exit_code == 0, r.output
    assert env["fc"]["calls"]() == [("super638", NOV)]
    assert env["conn"].execute("SELECT count(*) FROM draws WHERE game='super638'").fetchone()[0] == 2
    log = env["conn"].execute("SELECT game, month, ok, new_rows FROM fetch_log").fetchall()
    assert log == [("super638", NOV, True, 1)]


def test_update_month_boundary(env, monkeypatch):
    # 12/01（週二）22:00：大樂透缺 11/27 和 12/01 → 抓 11 月與 12 月
    freeze_now(monkeypatch, datetime(2026, 12, 1, 22, 0, tzinfo=TZ))
    _seed(env["conn"], "super638", [date(2026, 11, 26), date(2026, 11, 30)])
    _seed(env["conn"], "lotto649", [date(2026, 11, 24)])
    env["fc"]["responses"][("lotto649", NOV)] = _items("lotto649", [date(2026, 11, 24), date(2026, 11, 27)])
    env["fc"]["responses"][("lotto649", DEC)] = [make_item("lotto649", 115000003, date(2026, 12, 1))]
    r = _run("update", "--game", "lotto649")
    assert r.exit_code == 0, r.output
    assert sorted(env["fc"]["calls"]()) == [("lotto649", NOV), ("lotto649", DEC)]


def test_update_period_gap_refetches_span(env):
    # 期別 1、2、4 → 缺 3；前後兩期在 10 月與 11 月 → 兩個月都要重抓
    conn = env["conn"]
    items = [make_item("super638", 115000001, date(2026, 10, 26)),
             make_item("super638", 115000002, date(2026, 10, 29)),
             make_item("super638", 115000004, date(2026, 11, 23)),
             make_item("super638", 115000005, date(2026, 11, 26))]
    upsert(conn, [parse(SUPER638, it) for it in items])
    _seed(conn, "lotto649", LOTTO_DATES)
    env["fc"]["responses"][("super638", NOV)] = [make_item("super638", 115000003, date(2026, 11, 2)), *items[2:]]
    r = _run("update", "--force")
    assert r.exit_code == 0, r.output
    assert sorted(env["fc"]["calls"]()) == [("super638", date(2026, 10, 1)), ("super638", NOV)]
    status = json.loads((env["tmp"] / "status.json").read_text())
    assert status["games"]["super638"]["period_gaps"] == []


def test_update_api_failure_exit_1_and_logged(env):
    _seed(env["conn"], "lotto649", LOTTO_DATES)
    env["fc"]["responses"][("super638", NOV)] = FetchError("HTTP 503")
    r = _run("update", "--force")
    assert r.exit_code == 1, r.output
    rows = env["conn"].execute("SELECT game, ok, message FROM fetch_log").fetchall()
    assert rows == [("super638", False, "HTTP 503")]
    status = json.loads((env["tmp"] / "status.json").read_text())
    assert status["ok"] is False
    assert status["games"]["super638"]["missing_dates"] == ["2026-11-23", "2026-11-26"]


def test_update_parse_error_does_not_lose_other_months(env, monkeypatch):
    # 12/01：大樂透 11 月解析失敗、12 月成功 → 12 月要入庫，exit 1
    freeze_now(monkeypatch, datetime(2026, 12, 1, 22, 0, tzinfo=TZ))
    bad = make_item("lotto649", 115000002, date(2026, 11, 27))
    bad["drawNumberSize"] = [1, 1, 2, 3, 4, 5, 6]
    env["fc"]["responses"][("lotto649", NOV)] = [bad]
    env["fc"]["responses"][("lotto649", DEC)] = [make_item("lotto649", 115000003, date(2026, 12, 1))]
    r = _run("update", "--game", "lotto649")
    assert r.exit_code == 1
    assert env["conn"].execute("SELECT period FROM draws WHERE game='lotto649'").fetchall() == [(115000003,)]


def test_update_db_unreachable_exit_2(tmp_paths, fake_client, monkeypatch):
    freeze_now(monkeypatch, datetime(2026, 11, 26, 22, 0, tzinfo=TZ))   # 週四，威力彩開獎日
    monkeypatch.setattr(cli, "database_url", lambda: "postgresql://lotto:x@127.0.0.1:1/nope")
    r = _run("update")
    assert r.exit_code == 2
    assert fake_client["calls"]() == []
    status = json.loads((tmp_paths / "status.json").read_text())
    assert status["ok"] is False and status["error"].startswith("db:")


def test_update_unknown_game(env):
    r = _run("update", "--game", "lotto539")
    assert r.exit_code != 0


# ---------- backfill ----------

def test_backfill_uses_raw_without_api(env):
    month = date(2008, 1, 1)
    fetch.save_raw(SUPER638, month, {"content": {"superLotto638Res": [
        make_item("super638", 97000001, date(2008, 1, 24))], "totalSize": 1}})
    r = _run("backfill", "--game", "super638", "--since", "2008-01", "--until", "2008-01")
    assert r.exit_code == 0, r.output
    assert env["fc"]["calls"]() == []
    assert env["conn"].execute("SELECT period FROM draws").fetchall() == [(97000001,)]


def test_backfill_fetches_when_no_raw(env):
    env["fc"]["responses"][("super638", date(2008, 2, 1))] = [make_item("super638", 97000002, date(2008, 2, 4))]
    r = _run("backfill", "--game", "super638", "--since", "2008-02", "--until", "2008-02")
    assert r.exit_code == 0, r.output
    assert env["fc"]["calls"]() == [("super638", date(2008, 2, 1))]
    assert env["conn"].execute("SELECT ok, new_rows FROM fetch_log").fetchall() == [(True, 1)]


def test_backfill_refetch_ignores_raw(env):
    month = date(2008, 1, 1)
    fetch.save_raw(SUPER638, month, {"content": {"superLotto638Res": []}})
    r = _run("backfill", "--game", "super638", "--since", "2008-01", "--until", "2008-01", "--refetch")
    assert r.exit_code == 0, r.output
    assert env["fc"]["calls"]() == [("super638", month)]


def test_backfill_clamps_to_first_month(env):
    r = _run("backfill", "--game", "super638", "--since", "2007-06", "--until", "2008-01")
    assert r.exit_code == 0, r.output
    assert env["fc"]["calls"]() == [("super638", date(2008, 1, 1))]


def test_backfill_failure_continues_and_exit_1(env):
    env["fc"]["responses"][("super638", date(2008, 1, 1))] = FetchError("HTTP 500")
    env["fc"]["responses"][("super638", date(2008, 2, 1))] = [make_item("super638", 97000002, date(2008, 2, 4))]
    r = _run("backfill", "--game", "super638", "--since", "2008-01", "--until", "2008-02")
    assert r.exit_code == 1
    assert env["conn"].execute("SELECT period FROM draws").fetchall() == [(97000002,)]
    assert env["conn"].execute("SELECT month, ok FROM fetch_log ORDER BY id").fetchall() == [
        (date(2008, 1, 1), False), (date(2008, 2, 1), True)]


def test_backfill_raw_month_survives_later_failure(env):
    # raw 重新解析的月份不寫 fetch_log；後面某月失敗 rollback 時不能把它一起退掉
    fetch.save_raw(SUPER638, date(2008, 1, 1), {"content": {"superLotto638Res": [
        make_item("super638", 97000001, date(2008, 1, 24))]}})
    env["fc"]["responses"][("super638", date(2008, 2, 1))] = FetchError("HTTP 500")
    r = _run("backfill", "--game", "super638", "--since", "2008-01", "--until", "2008-02")
    assert r.exit_code == 1
    assert env["conn"].execute("SELECT period FROM draws").fetchall() == [(97000001,)]


def test_status_runs(env):
    _seed(env["conn"], "super638", SUPER_DATES)
    r = _run("status")
    assert r.exit_code == 0, r.output
    assert "威力彩" in r.output and "大樂透" in r.output


# ---------- 開獎日判斷（--force / special_draws.toml） ----------

def _no_db(monkeypatch):
    def boom():
        raise AssertionError("非開獎日不應連 DB")
    monkeypatch.setattr(cli, "_connect", boom)


def test_update_non_draw_day_no_db_no_requests(tmp_paths, fake_client, monkeypatch):
    freeze_now(monkeypatch, datetime(2026, 11, 29, 22, 0, tzinfo=TZ))   # 週日
    monkeypatch.setattr(cli.ingest, "load_special_dates", lambda *a, **k: {})
    _no_db(monkeypatch)
    r = _run("update")
    assert r.exit_code == 0, r.output
    assert fake_client["calls"]() == []
    assert not (tmp_paths / "status.json").exists()


def test_update_draw_day_checks_all_games(env):
    # 週五只開大樂透，但只要今天是任一彩種的開獎日，就順便補威力彩延遲的資料
    _seed(env["conn"], "lotto649", LOTTO_DATES)
    env["fc"]["responses"][("super638", NOV)] = _items("super638", SUPER_DATES)
    r = _run("update")
    assert r.exit_code == 0, r.output
    assert env["fc"]["calls"]() == [("super638", NOV)]
    status = json.loads((env["tmp"] / "status.json").read_text())
    assert set(status["games"]) == {"lotto649", "super638"}


def test_update_force_on_non_draw_day(env, monkeypatch):
    freeze_now(monkeypatch, datetime(2026, 11, 29, 22, 0, tzinfo=TZ))   # 週日
    monkeypatch.setattr(cli.ingest, "load_special_dates", lambda *a, **k: {})
    _seed(env["conn"], "lotto649", [date(2026, 11, 24), date(2026, 11, 27)])
    env["fc"]["responses"][("super638", NOV)] = _items("super638", SUPER_DATES)
    r = _run("update", "--force")
    assert r.exit_code == 0, r.output
    assert env["fc"]["calls"]() == [("super638", NOV)]


def test_update_special_date_makes_sunday_a_draw_day(env, monkeypatch):
    # 春節期間週日加開：toml 有列 → 當天要抓
    sunday = date(2026, 2, 15)
    freeze_now(monkeypatch, datetime(2026, 2, 15, 22, 0, tzinfo=TZ))
    monkeypatch.setattr(cli.ingest, "load_special_dates", lambda *a, **k: {"lotto649": {sunday}})
    env["fc"]["responses"][("lotto649", date(2026, 2, 1))] = [make_item("lotto649", 115000001, sunday)]
    r = _run("update")
    assert r.exit_code == 0, r.output
    assert ("lotto649", date(2026, 2, 1)) in env["fc"]["calls"]()


def test_status_reminds_missing_lunar_new_year_dates(env, monkeypatch):
    freeze_now(monkeypatch, datetime(2027, 1, 10, 12, 0, tzinfo=TZ))
    monkeypatch.setattr(cli.ingest, "load_special_dates", lambda *a, **k: {"lotto649": {date(2026, 2, 15)}})
    r = _run("status")
    assert r.exit_code == 0, r.output
    assert "2027" in r.output and "special_draws.toml" in r.output


def test_status_no_reminder_when_dates_present(env, monkeypatch):
    freeze_now(monkeypatch, datetime(2027, 1, 10, 12, 0, tzinfo=TZ))
    monkeypatch.setattr(cli.ingest, "load_special_dates", lambda *a, **k: {"lotto649": {date(2027, 2, 5)}})
    r = _run("status")
    assert r.exit_code == 0, r.output
    assert "special_draws.toml" not in r.output


def test_status_no_reminder_outside_jan_feb(env, monkeypatch):
    freeze_now(monkeypatch, datetime(2027, 3, 10, 12, 0, tzinfo=TZ))
    monkeypatch.setattr(cli.ingest, "load_special_dates", lambda *a, **k: {})
    r = _run("status")
    assert "special_draws.toml" not in r.output
