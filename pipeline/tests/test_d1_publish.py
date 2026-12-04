"""D1 同步與報表發布。

FakeBackend 用 sqlite3 記憶體資料庫套用真正的 db/d1/0001_init.sql，產生的 SQL 與參數會實際在 SQLite 上執行，
不連 Cloudflare。Postgres 端一律用 lotto_test。
"""

from __future__ import annotations

import json
import math
import sqlite3
from datetime import date, datetime

import httpx
import pandas as pd
import psycopg
import pytest
from typer.testing import CliRunner

from labs_lotto import cli, config, d1, ingest, publish
from labs_lotto.games import GAMES
from labs_lotto.lab.base import Report
from labs_lotto.lab.store import write_report

from conftest import freeze_now, make_item

D1_SCHEMA = (config.ROOT / "db" / "d1" / "0001_init.sql").read_text()
MIGRATION_002 = (config.ROOT / "db" / "migrations" / "002_report_meta_source.sql").read_text()


class FakeBackend:
    name = "remote"   # 模擬正式 D1：publish 會檢查凍結並更新 published_at

    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(D1_SCHEMA)
        self.batches: list[list[tuple[str, list]]] = []

    def execute(self, statements):
        self.batches.append([(s, list(p)) for s, p in statements])
        with self.db:  # 一個 batch = 一個 transaction（同 D1 batch）
            for sql, params in statements:
                d1.check_statement(sql, params)
                self.db.execute(sql, list(params))

    def query(self, sql, params=()):
        return [dict(r) for r in self.db.execute(sql, list(params))]

    @property
    def statements(self):
        return [s for b in self.batches for s in b]


@pytest.fixture(autouse=True)
def no_real_cloudflare(tmp_path, monkeypatch):
    """確保測試永遠不會讀到真的 cloudflare.env。"""
    monkeypatch.setenv("LABS_LOTTO_CLOUDFLARE_ENV", str(tmp_path / "no-such-cloudflare.env"))


@pytest.fixture
def pg(conn):
    """lotto_test：補上 002 欄位、清掉測試報表。"""
    has = conn.execute("""SELECT 1 FROM information_schema.columns
                          WHERE table_schema='report' AND table_name='meta' AND column_name='datasets'""").fetchone()
    if not has:
        conn.execute(MIGRATION_002)
    _drop_test_reports(conn)
    conn.commit()
    yield conn
    conn.rollback()
    _drop_test_reports(conn)
    conn.commit()


def _drop_test_reports(conn):
    for (t,) in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='report' AND tablename LIKE 'test\\_%'").fetchall():
        conn.execute(psycopg.sql.SQL("DROP TABLE report.{}").format(psycopg.sql.Identifier(t)))
    conn.execute("DELETE FROM report.meta WHERE slug LIKE 'test\\_%'")


@pytest.fixture
def status_file(tmp_path, monkeypatch):
    p = tmp_path / "status.json"
    monkeypatch.setattr(publish, "STATUS_FILE", p)
    return p


def _seed(conn, game, periods_dates):
    g = GAMES[game]
    ingest.upsert(conn, [ingest.parse(g, make_item(game, p, d)) for p, d in periods_dates])


# ---------- SQL 工具 ----------

def test_literal_and_inline():
    assert d1.literal(None) == "NULL"
    assert d1.literal(True) == "1"
    assert d1.literal(float("nan")) == "NULL"
    assert d1.literal("O'Brien") == "'O''Brien'"
    assert d1.inline("SELECT ?, ?", [1, "a'b"]) == "SELECT 1, 'a''b'"
    with pytest.raises(d1.D1Error):
        d1.inline("SELECT ?", [])


def test_multi_insert_respects_param_limit():
    cols = publish.DRAW_COLUMNS  # 14 欄 → 每個 statement 7 列
    stmts = d1.multi_insert("draws", cols, [[i] * len(cols) for i in range(20)])
    assert [len(p) // len(cols) for _, p in stmts] == [7, 7, 6]
    assert all(len(p) <= d1.MAX_PARAMS for _, p in stmts)


def test_chunked_text_and_row_limit():
    s = "字" * (d1.TEXT_CHUNK_CHARS * 2 + 5)
    chunks = d1.chunked_text(s)
    assert "".join(chunks) == s and len(chunks) == 3
    assert all(len(c.encode()) < d1.MAX_STATEMENT_BYTES for c in chunks)
    with pytest.raises(d1.D1Error):
        d1.chunked_text("x" * (d1.MAX_ROW_BYTES + 1))


def test_check_statement_limits():
    with pytest.raises(d1.D1Error):
        d1.check_statement("SELECT 1", [0] * 101)
    with pytest.raises(d1.D1Error):
        d1.check_statement("SELECT '" + "x" * d1.MAX_STATEMENT_BYTES + "'", [])


def test_remote_batches_and_hides_token(tmp_path):
    env = tmp_path / "cf.env"
    env.write_text("CF_ACCOUNT_ID=acc\nCF_API_TOKEN=supersecret\nCF_D1_DATABASE_ID=db\n")
    bodies = []

    def handler(req: httpx.Request):
        assert req.headers["authorization"] == "Bearer supersecret"
        assert req.url.path == "/client/v4/accounts/acc/d1/database/db/query"
        body = json.loads(req.content)
        bodies.append(body)
        if body.get("sql") == "BAD":
            return httpx.Response(400, json={"success": False, "errors": [{"message": "near BAD"}]})
        return httpx.Response(200, json={"success": True, "result": [{"results": [{"x": 1}]}]})

    be = d1.RemoteBackend(env, client=httpx.Client(transport=httpx.MockTransport(handler)))
    be.execute([("SELECT ?", [i]) for i in range(120)])
    assert [len(b["batch"]) for b in bodies] == [50, 50, 20]
    assert be.query("SELECT 1") == [{"x": 1}]
    with pytest.raises(d1.D1Error) as e:
        be.query("BAD")
    assert "supersecret" not in str(e.value)


def test_remote_missing_keys(tmp_path):
    env = tmp_path / "cf.env"
    env.write_text("CF_ACCOUNT_ID=acc\n")
    with pytest.raises(d1.D1Error, match="缺少"):
        d1.RemoteBackend(env)


def test_get_backend_default_is_local_without_env(tmp_path, monkeypatch):
    monkeypatch.setattr(d1, "WEB_DIR", tmp_path / "web")
    with pytest.raises(d1.D1Error, match="wrangler"):
        d1.LocalBackend(tmp_path / "web")
    assert not d1.remote_configured()


# ---------- sync ----------

def test_sync_incremental(pg, status_file):
    status_file.write_text(json.dumps({"ok": True, "run_at": "2026-11-26T21:30:00+08:00"}))
    _seed(pg, "super638", [(115000094, date(2026, 11, 23)), (115000095, date(2026, 11, 26))])
    _seed(pg, "lotto649", [(115000140, date(2026, 11, 27))])
    be = FakeBackend()

    assert publish.sync_draws(pg, be) == {"super638": 2, "lotto649": 1}
    row = be.query("SELECT * FROM draws WHERE game='super638' AND period=115000095")[0]
    assert (row["n1"], row["n6"], row["extra"], row["draw_date"]) == (1, 35, 1, "2026-11-26")
    assert json.loads(row["appear_order"])[-1] == 1
    prizes = json.loads(row["prizes"])
    assert [p["name"] for p in prizes] == ["頭獎", "普獎"] and prizes[1]["per_prize"] == 100
    assert prizes[0]["last_prize"] == 0
    state = json.loads(be.query("SELECT value FROM sync_state WHERE key='last_sync'")[0]["value"])
    assert state["periods"] == {"super638": 115000095, "lotto649": 115000140}
    assert json.loads(be.query("SELECT value FROM sync_state WHERE key='last_update_status'")[0]["value"])["ok"]

    assert publish.sync_draws(pg, be) == {"super638": 0, "lotto649": 0}

    _seed(pg, "super638", [(115000096, date(2026, 11, 30))])
    assert publish.sync_draws(pg, be) == {"super638": 1, "lotto649": 0}
    assert len(be.query("SELECT * FROM draws")) == 4

    assert publish.sync_draws(pg, be, full=True) == {"super638": 3, "lotto649": 1}
    assert len(be.query("SELECT * FROM draws")) == 4  # upsert，不重複


def test_sync_corrected_draw_overwrites_on_full(pg, status_file):
    _seed(pg, "lotto649", [(115000140, date(2026, 11, 27))])
    be = FakeBackend()
    publish.sync_draws(pg, be)
    g = GAMES["lotto649"]
    ingest.upsert(pg, [ingest.parse(g, make_item("lotto649", 115000140, date(2026, 11, 27), main=[1, 2, 3, 4, 5, 6], extra=7))])
    publish.sync_draws(pg, be, full=True)
    assert be.query("SELECT n1, extra FROM draws")[0] == {"n1": 1, "extra": 7}


def test_sync_full_backfills_last_prize_on_existing_rows(pg, status_file):
    # D1 裡已有舊格式（prizes 沒有 last_prize）的列：--full 要覆寫，補上 last_prize
    item = make_item("super638", 115000095, date(2026, 11, 26))
    item["super638JackpotAssign"] = {"prize": 18292757, "lastPrize": 157423713, "winnerCount": 0, "perPrize": 0}
    ingest.upsert(pg, [ingest.parse(GAMES["super638"], item)])
    be = FakeBackend()
    publish.sync_draws(pg, be)
    old = [{"tier": 1, "name": "頭獎", "prize": 18292757, "winner_count": 0, "per_prize": 0}]
    be.db.execute("UPDATE draws SET prizes = ? WHERE period = 115000095", [json.dumps(old)])
    be.db.commit()

    assert publish.sync_draws(pg, be) == {"super638": 0, "lotto649": 0}   # 增量不會動舊列
    assert "last_prize" not in json.loads(be.query("SELECT prizes FROM draws")[0]["prizes"])[0]

    assert publish.sync_draws(pg, be, full=True)["super638"] == 1
    rows = be.query("SELECT prizes FROM draws")
    assert len(rows) == 1
    jackpot = json.loads(rows[0]["prizes"])[0]
    assert (jackpot["prize"], jackpot["last_prize"], jackpot["winner_count"]) == (18292757, 157423713, 0)


# ---------- publish ----------

def _make_report(pg, slug="test_hot_s638_1", rows=3, big=False):
    df = pd.DataFrame({
        "period": list(range(rows)),
        "draw_date": [date(2026, 1, 1)] * rows,
        "value": [1.5, float("nan"), 3.0] * (rows // 3) + [0.0] * (rows % 3),
        "label": [("很長的標籤" * 200) if big else f"r{i}" for i in range(rows)],
        "hit": [True, False, True] * (rows // 3) + [False] * (rows % 3),
    })
    rep = Report(datasets={"main": df, "overview": pd.DataFrame({"metric": ["期數"], "strategy": [rows]})},
                 charts=[{"title": "表", "dataset": "overview", "type": "table"},
                         {"title": "圖", "dataset": "main", "option": {"series": [{"type": "bar"}]}}],
                 description="測試")
    write_report(pg, slug, "測試報表", "super638", rep, source="tests", kind="build", params={"w": 1}, as_of=115000095)
    pg.commit()
    return slug


def test_publish_converts_and_freezes(pg):
    slug = _make_report(pg)
    be = FakeBackend()
    info = publish.publish(pg, be, slug)
    assert info["rows"] == {"main": 3, "overview": 1}

    r = be.query("SELECT * FROM reports WHERE slug=?", [slug])[0]
    charts = json.loads(r["charts"])
    assert [c["dataset"] for c in charts] == ["overview", "main"] and all("table" not in c for c in charts)
    assert json.loads(r["params"]) == {"w": 1} and r["as_of_period"] == 115000095

    ds = be.query("SELECT * FROM report_datasets WHERE slug=? AND name='main'", [slug])[0]
    cols, rows = json.loads(ds["columns"]), json.loads(ds["rows"])
    assert cols == ["period", "draw_date", "value", "label", "hit"]
    assert rows[0] == [0, "2026-01-01", 1.5, "r0", True]
    assert rows[1][2] is None  # NaN → null

    assert pg.execute("SELECT published_at FROM report.meta WHERE slug=%s", (slug,)).fetchone()[0] is not None
    with pytest.raises(publish.AlreadyPublished):
        publish.publish(pg, be, slug)
    publish.publish(pg, be, slug, force=True)
    assert len(be.query("SELECT * FROM report_datasets WHERE slug=?", [slug])) == 2


def test_publish_large_dataset_is_chunked(pg):
    slug = _make_report(pg, slug="test_big_s638_1", rows=90, big=True)
    be = FakeBackend()
    publish.publish(pg, be, slug)
    appends = [s for s, _ in be.statements if s.startswith("UPDATE report_datasets SET rows = rows ||")]
    assert appends, "大資料應分段附加"
    rows = json.loads(be.query("SELECT rows FROM report_datasets WHERE slug=? AND name='main'", [slug])[0]["rows"])
    assert len(rows) == 90 and rows[89][3].startswith("很長的標籤")


def test_publish_unknown_slug(pg):
    with pytest.raises(publish.NotFound):
        publish.publish(pg, FakeBackend(), "test_nope")


def test_unpublish(pg):
    slug = _make_report(pg)
    be = FakeBackend()
    publish.publish(pg, be, slug)
    assert publish.unpublish(pg, be, slug)
    assert be.query("SELECT * FROM reports") == [] and be.query("SELECT * FROM report_datasets") == []
    assert pg.execute("SELECT published_at FROM report.meta WHERE slug=%s", (slug,)).fetchone()[0] is None
    assert not publish.unpublish(pg, be, "test_nope")


def test_to_jsonable():
    import decimal
    assert publish.to_jsonable(decimal.Decimal("3")) == 3
    assert publish.to_jsonable(decimal.Decimal("1.25")) == 1.25
    assert publish.to_jsonable(decimal.Decimal("NaN")) is None
    assert publish.to_jsonable(datetime(2026, 1, 1, 8, 0)) == "2026-01-01T08:00:00"
    assert publish.to_jsonable(math.inf) is None


# ---------- CLI ----------

runner = CliRunner()


def test_cli_publish_and_reports(pg, monkeypatch):
    slug = _make_report(pg)
    be = FakeBackend()
    monkeypatch.setattr(d1, "get_backend", lambda target=None: be)
    r = runner.invoke(cli.app, ["publish", slug])
    assert r.exit_code == 0, r.output
    r = runner.invoke(cli.app, ["publish", slug])
    assert r.exit_code == 1 and "--force" in r.output
    r = runner.invoke(cli.app, ["reports"])
    assert slug in r.output and "已發布" in r.output


def test_cli_bad_target():
    r = runner.invoke(cli.app, ["sync", "--target", "moon"])
    assert r.exit_code == 2


# ---------- update 之後自動同步 ----------

@pytest.fixture
def update_env(pg, tmp_paths, fake_client, monkeypatch):
    freeze_now(monkeypatch, datetime(2026, 11, 26, 22, 0, tzinfo=config.TZ))  # 週四，威力彩開獎日
    monkeypatch.setattr(cli.ingest, "load_special_dates", lambda *a, **k: {})
    calls = []
    monkeypatch.setattr(publish, "sync_draws", lambda conn, backend, full=False: calls.append(backend) or {})
    monkeypatch.setattr(d1, "get_backend", lambda target=None: "remote-backend")
    return {"calls": calls, "fc": fake_client}


def _fill_week(pg):
    _seed(pg, "super638", [(115000093, date(2026, 11, 19)), (115000094, date(2026, 11, 23))])
    _seed(pg, "lotto649", [(115000139, date(2026, 11, 20)), (115000140, date(2026, 11, 24))])


def test_update_syncs_when_configured_and_new(update_env, pg, monkeypatch):
    _fill_week(pg)
    update_env["fc"]["responses"][("super638", date(2026, 11, 1))] = [make_item("super638", 115000095, date(2026, 11, 26))]
    monkeypatch.setattr(d1, "remote_configured", lambda: True)
    r = runner.invoke(cli.app, ["update"])
    assert r.exit_code == 0, r.output
    assert update_env["calls"] == ["remote-backend"]


def test_update_skips_sync_without_env(update_env, pg):
    _fill_week(pg)
    update_env["fc"]["responses"][("super638", date(2026, 11, 1))] = [make_item("super638", 115000095, date(2026, 11, 26))]
    r = runner.invoke(cli.app, ["update"])
    assert r.exit_code == 0, r.output
    assert update_env["calls"] == []


def test_update_syncs_even_without_new_rows(update_env, pg, monkeypatch):
    # 沒有新期別也要檢查：上次同步失敗的資料在這裡補上（sync_draws 本身是增量的）
    _fill_week(pg)
    _seed(pg, "super638", [(115000095, date(2026, 11, 26))])
    monkeypatch.setattr(d1, "remote_configured", lambda: True)
    r = runner.invoke(cli.app, ["update"])
    assert r.exit_code == 0, r.output
    assert len(update_env["calls"]) == 1


def test_update_sync_failure_does_not_change_exit(update_env, pg, monkeypatch):
    _fill_week(pg)
    update_env["fc"]["responses"][("super638", date(2026, 11, 1))] = [make_item("super638", 115000095, date(2026, 11, 26))]
    monkeypatch.setattr(d1, "remote_configured", lambda: True)

    def boom(*a, **k):
        raise RuntimeError("D1 down")

    monkeypatch.setattr(publish, "sync_draws", boom)
    r = runner.invoke(cli.app, ["update"])
    assert r.exit_code == 0, r.output


def test_local_publish_is_preview_only(pg):
    """local（本機預覽）不檢查凍結、不改 published_at，之後正式發布不受影響。"""
    from labs_lotto.lab.base import Report
    from labs_lotto.lab.store import write_report
    import pandas as pd

    write_report(pg, "preview_demo", "預覽", "super638",
                 Report(datasets={"t": pd.DataFrame({"a": [1]})}, charts=[{"title": "t", "dataset": "t", "type": "table"}]),
                 source=None, kind="manual", params={}, as_of=None)
    local = FakeBackend()
    local.name = "local"
    publish.publish(pg, local, "preview_demo")
    publish.publish(pg, local, "preview_demo")   # 重複預覽不會被擋
    assert pg.execute("SELECT published_at FROM report.meta WHERE slug='preview_demo'").fetchone()[0] is None


def test_section_chart_passes_through(pg):
    """段落標題（type 'section'）沒有 dataset：寫入 report.meta 和發布到 D1 都原樣保留，順序不變。"""
    sec1 = {"type": "section", "title": "第一區（1–38 選 6）"}
    sec2 = {"type": "section", "title": "第二區（1–8 選 1）"}
    write_report(pg, "test_section_demo", "段落", "super638",
                 Report(datasets={"t": pd.DataFrame({"a": [1]})},
                        charts=[sec1, {"title": "t", "dataset": "t", "type": "table"}, sec2]),
                 source=None, kind="build", params={}, as_of=None)
    stored = pg.execute("SELECT charts FROM report.meta WHERE slug='test_section_demo'").fetchone()[0]
    assert stored[0] == sec1 and stored[2] == sec2
    be = FakeBackend()
    publish.publish(pg, be, "test_section_demo")
    charts = json.loads(be.query("SELECT charts FROM reports WHERE slug='test_section_demo'")[0]["charts"])
    assert charts == [sec1, {"title": "t", "dataset": "t", "type": "table"}, sec2]


def test_with_retry_rounds(monkeypatch):
    """3 次 → 等 60 秒 → 3 次 → 等 60 秒 → 3 次；非連線錯誤不重試。"""
    sleeps: list[float] = []
    calls = {"n": 0}

    def flaky_until(k):
        def fn():
            calls["n"] += 1
            if calls["n"] < k:
                raise httpx.RemoteProtocolError("Server disconnected")
            return "ok"
        return fn

    assert d1.with_retry(flaky_until(5), "t", sleep=sleeps.append) == "ok"
    assert calls["n"] == 5 and sleeps == [5, 5, 60, 5]

    calls["n"], sleeps[:] = 0, []
    with pytest.raises(d1.D1Error, match="試了 9 次") as ei:
        d1.with_retry(flaky_until(99), "t", sleep=sleeps.append)
    assert ei.value.transient and calls["n"] == 9 and sleeps == [5, 5, 60, 5, 5, 60, 5, 5]

    calls["n"] = 0

    def sql_error():
        calls["n"] += 1
        raise d1.D1Error("D1 錯誤：no such table")
    with pytest.raises(d1.D1Error, match="no such table"):
        d1.with_retry(sql_error, "t", sleep=sleeps.append)
    assert calls["n"] == 1


def test_remote_5xx_is_transient(tmp_path):
    env = tmp_path / "cf.env"
    env.write_text("CF_ACCOUNT_ID=a\nCF_API_TOKEN=t\nCF_D1_DATABASE_ID=d\n")
    codes = iter([502, 400])

    def handler(req):
        c = next(codes)
        return httpx.Response(c, json={"success": False, "errors": [{"message": f"e{c}"}]})
    be = d1.RemoteBackend(env, client=httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(d1.D1Error) as e1:
        be.query("SELECT 1")
    with pytest.raises(d1.D1Error) as e2:
        be.query("SELECT 1")
    assert e1.value.transient and not e2.value.transient


def test_publish_retry_resends_whole_report_without_duplicates(pg, monkeypatch):
    """連線在 D1 已寫入後才斷：整批重送（先 DELETE）不會讓分段附加的資料重複。"""
    monkeypatch.setattr(d1, "TEXT_CHUNK_CHARS", 10)   # 逼資料分很多段 `rows = rows || ?`
    monkeypatch.setattr(d1.time, "sleep", lambda s: None)
    slug = _make_report(pg)

    class Flaky(FakeBackend):
        fails = 2

        def execute(self, statements):
            super().execute(statements)
            if Flaky.fails and any("report_datasets" in s for s, _ in statements):
                Flaky.fails -= 1
                raise httpx.ReadError("connection reset")

    be = Flaky()
    publish.publish(pg, be, slug)
    rows = json.loads(be.query("SELECT rows FROM report_datasets WHERE slug=? AND name='main'", [slug])[0]["rows"])
    assert len(rows) == 3


# ---------- 站主專用的 dataset（report_datasets.private，0004_private.sql） ----------

def test_publish_marks_private_datasets(pg):
    df = pd.DataFrame({"x": [1, 2]})
    rep = Report(datasets={"next_main": df, "score_main": df},
                 charts=[{"title": "n", "dataset": "next_main", "type": "table"},
                         {"title": "s", "dataset": "score_main", "type": "table"}])
    slug = "test_priv_s638_1"
    # 不存在的名稱（例如大樂透沒有的第二區）不記
    write_report(pg, slug, "t", "super638", rep, source="tests", kind="build", params={}, as_of=1,
                 private_datasets=["next_main", "next_second"])
    pg.commit()
    assert pg.execute("SELECT private_datasets FROM report.meta WHERE slug = %s", (slug,)).fetchone()[0] == ["next_main"]

    be = FakeBackend()
    assert "private" not in {r["name"] for r in be.query("SELECT name FROM pragma_table_info('report_datasets')")}
    info = publish.publish(pg, be, slug)                 # 沒有欄位 → 自動補上
    assert info["private"] == ["next_main"]
    got = {r["name"]: r["private"] for r in be.query("SELECT name, private FROM report_datasets WHERE slug = ?", [slug])}
    assert got == {"next_main": 1, "score_main": 0}
    publish.publish(pg, be, slug, force=True)
    assert sum("ADD COLUMN private" in s for s, _ in be.statements) == 1

    # 沒有 private_datasets 的報表：全部 0
    other = _make_report(pg)
    publish.publish(pg, be, other)
    assert {r["private"] for r in be.query("SELECT private FROM report_datasets WHERE slug = ?", [other])} == {0}


def test_private_migration_flags_existing_d1_datasets():
    """0004_private.sql 的 UPDATE：已經在 D1 的 ml_predict／evolve_overfit 舊報表，下一期輸出也標成 private。"""
    be = FakeBackend()
    rows = [("ml_predict_s638_115000096", n) for n in
            ("next_main", "next_main_top", "next_second", "score_second", "score_main", "features")]
    rows += [("ml_predict_l649_115000110", "next_main"), ("ml_predict_l649_115000110", "next_main_top"),
             ("evolve_overfit_l649_115000110", "next_pick"), ("evolve_overfit_l649_115000110", "summary"),
             ("evolve_overfit_l649_115000110", "best_rule"),
             ("hot_numbers_s638_115000096", "next_main"),          # 別的策略：不動
             ("mlxpredict_s638_1", "next_main"),                    # _ 有跳脫，不會被 ml_predict_ 吃到
             ("evolve_overfit2_s638_1", "next_pick")]
    for slug, name in rows:
        be.db.execute("INSERT INTO report_datasets (slug, name, columns, rows) VALUES (?, ?, '[]', '[]')", [slug, name])
    assert publish.ensure_private_column(be) is True
    assert publish.ensure_private_column(be) is False      # 同一個 backend 只檢查一次
    flagged = {(r["slug"], r["name"]) for r in be.query("SELECT slug, name FROM report_datasets WHERE private = 1")}
    assert flagged == {("ml_predict_s638_115000096", "next_main"), ("ml_predict_s638_115000096", "next_main_top"),
                       ("ml_predict_s638_115000096", "next_second"), ("ml_predict_l649_115000110", "next_main"),
                       ("ml_predict_l649_115000110", "next_main_top"), ("evolve_overfit_l649_115000110", "next_pick"),
                       ("evolve_overfit_l649_115000110", "best_rule")}

    # 已經有欄位的 D1：不再 ALTER、不再 UPDATE
    be2 = FakeBackend()
    be2.db.execute("ALTER TABLE report_datasets ADD COLUMN private INTEGER NOT NULL DEFAULT 0")
    assert publish.ensure_private_column(be2) is False
    assert be2.statements == []
