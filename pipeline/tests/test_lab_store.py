from datetime import date

import pandas as pd
import pytest

from labs_lotto.lab.base import Report
from labs_lotto.lab.store import AlreadyPublished, make_slug, write_report


def test_make_slug_basic_and_only_changed_params():
    assert make_slug("hot_numbers", "super638", 115000095, {"window": 100}, {"window": 100}) == "hot_numbers_s638_115000095"
    assert make_slug("hot_numbers", "lotto649", 115000095, {"window": 50}, {"window": 100}) == "hot_numbers_l649_115000095_window50"


def test_make_slug_sanitizes_and_limits_length():
    s = make_slug("My-Strategy!", "super638", 1, {}, {})
    assert s == "mystrategy_s638_1"
    long = make_slug("a" * 60, "super638", 115000095, {"param_x": 123}, {})
    assert len(long) == 44
    assert long[:37] == ("a" * 60)[:37] and long[37] == "_"
    # 雜湊讓前綴相同的長 slug 仍可區分
    other = make_slug("a" * 60, "super638", 115000096, {"param_x": 123}, {})
    assert long != other and len(other) == 44
    # 加上 __picks 仍不超過 63
    assert len(f"{long}__overview") <= 63


def test_make_slug_distinct_param_values_do_not_collide():
    a = make_slug("s", "super638", 1, {"w": 1.5}, {})
    b = make_slug("s", "super638", 1, {"w": 15}, {})
    c = make_slug("s", "super638", 1, {"x": -1}, {})
    d = make_slug("s", "super638", 1, {"x": 1}, {})
    assert a != b and c != d


def _cols(conn, table):
    return dict(conn.execute(
        "SELECT column_name, data_type FROM information_schema.columns WHERE table_schema='report' AND table_name=%s",
        (table,)).fetchall())


def _report(**dfs):
    return Report(datasets=dfs, charts=[{"title": "t", "dataset": next(iter(dfs)), "type": "table"}], description="d")


def test_write_report_types_and_rows(report_conn):
    df = pd.DataFrame({
        "i": [1, 2], "f": [1.5, None], "b": [True, False],
        "d": [date(2026, 1, 1), date(2026, 1, 2)], "t": ["a", "b"], "lst": [[1, 2], [3]],
    })
    tables = write_report(report_conn, "t_types", "標題", "super638", _report(x=df),
                          source="strategies/x.py", kind="build", params={"a": 1}, as_of=115000001)
    assert tables == ["t_types__x"]
    cols = _cols(report_conn, "t_types__x")
    assert cols == {"i": "bigint", "f": "double precision", "b": "boolean", "d": "date", "t": "text", "lst": "text"}
    rows = report_conn.execute('SELECT i, f, b, d, t, lst FROM report."t_types__x" ORDER BY i').fetchall()
    assert rows[0] == (1, 1.5, True, date(2026, 1, 1), "a", "[1, 2]")
    assert rows[1][1] is None
    meta = report_conn.execute(
        "SELECT title, game, kind, params, as_of_period, datasets, source FROM report.meta WHERE slug='t_types'").fetchone()
    assert meta == ("標題", "super638", "build", {"a": 1}, 115000001, ["t_types__x"], "strategies/x.py")


def test_write_report_chart_dataset_becomes_table(report_conn):
    r = Report(datasets={"a": pd.DataFrame({"x": [1]})},
               charts=[{"title": "c", "dataset": "a", "option": {"series": []}}, {"title": "free", "option": {}}])
    write_report(report_conn, "t_charts", "c", None, r, source=None, kind="manual", params={}, as_of=None)
    charts = report_conn.execute("SELECT charts FROM report.meta WHERE slug='t_charts'").fetchone()[0]
    assert charts[0] == {"title": "c", "table": "report.t_charts__a", "option": {"series": []}}
    assert "dataset" not in charts[0]
    assert charts[1] == {"title": "free", "option": {}}
    # 原本的 Report 物件不被改動
    assert r.charts[0]["dataset"] == "a"


def test_rerun_drops_old_tables(report_conn):
    df = pd.DataFrame({"x": [1]})
    write_report(report_conn, "t_rerun", "t", None, _report(a=df, b=df), source=None, kind="build", params={}, as_of=None)
    write_report(report_conn, "t_rerun", "t", None, _report(a=pd.DataFrame({"y": [2, 3]})),
                 source=None, kind="build", params={}, as_of=None)
    left = {r[0] for r in report_conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='report' AND tablename LIKE 't_rerun%'")}
    assert left == {"t_rerun__a"}
    assert _cols(report_conn, "t_rerun__a") == {"y": "bigint"}
    assert report_conn.execute("SELECT datasets FROM report.meta WHERE slug='t_rerun'").fetchone()[0] == ["t_rerun__a"]


def test_published_report_refuses_without_overwrite(report_conn):
    df = pd.DataFrame({"x": [1]})
    write_report(report_conn, "t_pub", "t", None, _report(a=df), source=None, kind="build", params={}, as_of=None)
    report_conn.execute("UPDATE report.meta SET published_at = now() WHERE slug='t_pub'")
    report_conn.commit()
    with pytest.raises(AlreadyPublished):
        write_report(report_conn, "t_pub", "t2", None, _report(a=pd.DataFrame({"x": [9]})),
                     source=None, kind="build", params={}, as_of=None)
    assert report_conn.execute('SELECT x FROM report."t_pub__a"').fetchone()[0] == 1   # 沒被動到
    write_report(report_conn, "t_pub", "t2", None, _report(a=pd.DataFrame({"x": [9]})),
                 source=None, kind="build", params={}, as_of=None, overwrite=True)
    assert report_conn.execute('SELECT x FROM report."t_pub__a"').fetchone()[0] == 9


def test_too_long_table_name_rejected_and_rolled_back(report_conn):
    df = pd.DataFrame({"x": [1]})
    with pytest.raises(ValueError, match="表名太長"):
        write_report(report_conn, "t_long", "t", None, Report(datasets={"ok": df, "n" * 70: df}),
                     source=None, kind="build", params={}, as_of=None)
    report_conn.rollback()
    assert report_conn.execute("SELECT count(*) FROM report.meta WHERE slug='t_long'").fetchone()[0] == 0
    assert report_conn.execute("SELECT to_regclass('report.t_long__ok')").fetchone()[0] is None


def test_numpy_scalars_and_nan(report_conn):
    import numpy as np
    df = pd.DataFrame({"a": np.array([1, 2], dtype=np.int16), "f": [np.float32(0.5), np.nan]})
    write_report(report_conn, "t_np", "t", None, _report(x=df), source=None, kind="build", params={}, as_of=None)
    assert report_conn.execute('SELECT a, f FROM report."t_np__x" ORDER BY a').fetchall() == [(1, 0.5), (2, None)]


def test_nullable_int_column(report_conn):
    df = pd.DataFrame({"a": pd.array([1, None], dtype="Int64")})
    write_report(report_conn, "t_na", "t", None, _report(x=df), source=None, kind="build", params={}, as_of=None)
    assert report_conn.execute('SELECT a FROM report."t_na__x" ORDER BY a NULLS LAST').fetchall() == [(1,), (None,)]
