"""Postgres → D1：開獎同步（sync）與報表發布（publish / unpublish）。

D1 schema 見 db/d1/0001_init.sql（reports.hidden 見 0003_report_hidden.sql，report_datasets.private 見
0004_private.sql），網站 API 見 db/d1/API.md。
"""

from __future__ import annotations

import datetime as dt
import decimal
import json
import logging
import math
from typing import Any

import psycopg
from psycopg import sql as pgsql

from .config import ROOT, STATUS_FILE, TZ
from .d1 import Backend, Statement, chunked_text, multi_insert, with_retry
from .games import GAMES
from .lab.rules import tier_names

log = logging.getLogger(__name__)

DRAW_COLUMNS = ["game", "period", "draw_date", "n1", "n2", "n3", "n4", "n5", "n6",
                "extra", "appear_order", "sell_amount", "total_amount", "prizes"]
DRAW_CONFLICT = "ON CONFLICT (game, period) DO UPDATE SET " + ", ".join(
    f"{c} = excluded.{c}" for c in DRAW_COLUMNS if c not in ("game", "period"))


class AlreadyPublished(RuntimeError):
    pass


class NotFound(RuntimeError):
    pass


def _json(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def to_jsonable(v: Any) -> Any:
    """Postgres 值 → JSON 可用的值：日期轉 ISO、Decimal 轉數字、NaN/inf 轉 null。"""
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, float):
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(v, decimal.Decimal):
        if not v.is_finite():
            return None
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat()
    if isinstance(v, (list, tuple)):
        return [to_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {str(k): to_jsonable(x) for k, x in v.items()}
    return v


def _now_iso() -> str:
    return dt.datetime.now(TZ).isoformat(timespec="seconds")


def _state(backend: Backend, key: str) -> dict | None:
    rows = backend.query("SELECT value FROM sync_state WHERE key = ?", [key])
    return json.loads(rows[0]["value"]) if rows else None


def _set_state(key: str, value: dict) -> Statement:
    return ("INSERT INTO sync_state (key, value) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value", [key, _json(value)])


# ---------- 開獎同步 ----------

def draw_rows(conn: psycopg.Connection, game: str, after_period: int | None) -> list[list[Any]]:
    names = tier_names(game)
    q = """
        SELECT d.period, d.draw_date, d.numbers, d.extra, d.appear_order, d.sell_amount, d.total_amount,
               coalesce(json_agg(json_build_object('tier', p.tier, 'prize', p.prize, 'last_prize', p.last_prize,
                        'winner_count', p.winner_count, 'per_prize', p.per_prize) ORDER BY p.tier)
                        FILTER (WHERE p.tier IS NOT NULL), '[]')
        FROM draws d LEFT JOIN prizes p USING (game, period)
        WHERE d.game = %s AND (%s::int IS NULL OR d.period > %s::int)
        GROUP BY d.game, d.period ORDER BY d.period
    """
    out = []
    for period, draw_date, numbers, extra, appear, sell, total, prizes in conn.execute(q, (game, after_period, after_period)):
        prizes = [{"tier": p["tier"], "name": names.get(p["tier"], str(p["tier"])), "prize": p["prize"],
                   "last_prize": p["last_prize"], "winner_count": p["winner_count"], "per_prize": p["per_prize"]} for p in prizes]
        out.append([game, int(period), draw_date.isoformat(), *[int(n) for n in numbers], int(extra),
                    _json([int(n) for n in appear]), sell, total, _json(prizes)])
    return out


def sync_draws(conn: psycopg.Connection, backend: Backend, full: bool = False) -> dict[str, int]:
    """把新期別 upsert 到 D1，回傳 {彩種: 送出的期數}。

    full=True：不看 last_sync，所有期別整批重送；DRAW_CONFLICT 是 ON CONFLICT DO UPDATE，
    所以 D1 既有的列會被覆寫（例如 prizes JSON 新增欄位後要回填舊期別）。"""
    prev = (_state(backend, "last_sync") or {}) if not full else {}
    synced = dict(prev.get("periods", {}))
    statements: list[Statement] = []
    sent: dict[str, int] = {}
    for code in GAMES:
        after = None if full else synced.get(code)
        rows = draw_rows(conn, code, after)
        sent[code] = len(rows)
        if rows:
            statements += multi_insert("draws", DRAW_COLUMNS, rows, DRAW_CONFLICT)
            synced[code] = max(r[1] for r in rows)
        elif code not in synced:
            latest = conn.execute("SELECT max(period) FROM draws WHERE game = %s", (code,)).fetchone()[0]
            if latest is not None:
                synced[code] = int(latest)
    statements.append(_set_state("last_sync", {"at": _now_iso(), "periods": synced, "sent": sent, "full": full}))
    if STATUS_FILE.exists():
        try:
            statements.append(_set_state("last_update_status", json.loads(STATUS_FILE.read_text())))
        except ValueError:
            log.warning("status.json 不是合法 JSON，略過 last_update_status")
    backend.execute(statements)
    log.info("D1（%s）同步：%s", backend.name, ", ".join(f"{k} {v} 期" for k, v in sent.items()))
    return sent


# ---------- 報表 ----------

def _meta(conn: psycopg.Connection, slug: str) -> dict:
    cur = conn.execute(
        """SELECT slug, title, game, description, kind, params, as_of_period, charts, datasets, published_at, hidden,
                  private_datasets
           FROM report.meta WHERE slug = %s""", (slug,))
    row = cur.fetchone()
    if not row:
        raise NotFound(f"report.meta 沒有 {slug}（先跑 lotto lab run，或用 lotto reports 看有哪些）")
    return dict(zip([d.name for d in cur.description], row))


def _dataset_name(slug: str, table: str) -> str:
    t = table.removeprefix("report.")
    prefix = f"{slug}__"
    if not t.startswith(prefix):
        raise ValueError(f"表 {table} 不屬於報表 {slug}（應為 report.{prefix}<名稱>）")
    return t[len(prefix):]


def report_statements(conn: psycopg.Connection, slug: str) -> tuple[list[Statement], dict]:
    m = _meta(conn, slug)
    charts = []
    for c in m["charts"] or []:
        c = dict(c)
        if "table" in c:
            c["dataset"] = _dataset_name(slug, c.pop("table"))
        charts.append(c)

    published_at = _now_iso()
    statements: list[Statement] = [
        ("DELETE FROM report_datasets WHERE slug = ?", [slug]),
        ("INSERT INTO reports (slug, title, game, description, kind, params, as_of_period, charts, published_at, hidden) "
         "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (slug) DO UPDATE SET "
         "title = excluded.title, game = excluded.game, description = excluded.description, kind = excluded.kind, "
         "params = excluded.params, as_of_period = excluded.as_of_period, charts = excluded.charts, "
         "published_at = excluded.published_at, hidden = excluded.hidden",
         [slug, m["title"], m["game"], m["description"], m["kind"], _json(to_jsonable(m["params"] or {})),
          m["as_of_period"], _json(to_jsonable(charts)), published_at, 1 if m.get("hidden") else 0]),
    ]
    private = set(m.get("private_datasets") or [])
    sizes = {}
    for table in m["datasets"] or []:
        name = _dataset_name(slug, table)
        t = table.removeprefix("report.")
        cur = conn.execute(pgsql.SQL("SELECT * FROM report.{}").format(pgsql.Identifier(t)))
        columns = [d.name for d in cur.description]
        rows = [[to_jsonable(v) for v in r] for r in cur.fetchall()]
        chunks = chunked_text(_json(rows))
        sizes[name] = len(rows)
        statements.append(("INSERT INTO report_datasets (slug, name, columns, rows, private) VALUES (?, ?, ?, ?, ?)",
                           [slug, name, _json(columns), chunks[0], 1 if name in private else 0]))
        for ch in chunks[1:]:
            statements.append(("UPDATE report_datasets SET rows = rows || ? WHERE slug = ? AND name = ?",
                               [ch, slug, name]))
    missing = {c["dataset"] for c in charts if "dataset" in c} - set(sizes)
    if missing:
        raise ValueError(f"charts 引用了不存在的 dataset：{sorted(missing)}")
    return statements, {"meta": m, "rows": sizes, "published_at": published_at, "private": sorted(private & set(sizes))}


HIDDEN_SCHEMA_FILE = ROOT / "db" / "d1" / "0003_report_hidden.sql"


def ensure_hidden_column(backend: Backend) -> bool:
    """D1 的 reports 還沒有 hidden 欄位（0003_report_hidden.sql）就補上，遠端不用手動套用 migration。
    同一個 backend 只檢查一次。回傳這次有沒有補。"""
    if getattr(backend, "_hidden_column_ok", False):
        return False
    rows = backend.query("SELECT name FROM pragma_table_info('reports') WHERE name = 'hidden'")
    added = False
    if not rows:
        text = "\n".join(line.split("--", 1)[0] for line in HIDDEN_SCHEMA_FILE.read_text().splitlines())
        backend.execute([(s.strip(), []) for s in text.split(";") if s.strip()])
        log.info("D1（%s）reports 補上 hidden 欄位", getattr(backend, "name", "?"))
        added = True
    try:
        backend._hidden_column_ok = True
    except AttributeError:
        pass
    return added


PRIVATE_SCHEMA_FILE = ROOT / "db" / "d1" / "0004_private.sql"


def ensure_private_column(backend: Backend) -> bool:
    """D1 的 report_datasets 還沒有 private 欄位（0004_private.sql）就補上，並補標已發布的舊報表；
    遠端不用手動套用 migration。同一個 backend 只檢查一次。回傳這次有沒有補。"""
    if getattr(backend, "_private_column_ok", False):
        return False
    rows = backend.query("SELECT name FROM pragma_table_info('report_datasets') WHERE name = 'private'")
    added = False
    if not rows:
        text = "\n".join(line.split("--", 1)[0] for line in PRIVATE_SCHEMA_FILE.read_text().splitlines())
        backend.execute([(s.strip(), []) for s in text.split(";") if s.strip()])   # 同一個 batch：ALTER + UPDATE
        log.info("D1（%s）report_datasets 補上 private 欄位", getattr(backend, "name", "?"))
        added = True
    try:
        backend._private_column_ok = True
    except AttributeError:
        pass
    return added


def ensure_columns(backend: Backend) -> None:
    ensure_hidden_column(backend)
    ensure_private_column(backend)


def publish(conn: psycopg.Connection, backend: Backend, slug: str, force: bool = False) -> dict:
    """published_at 只記錄「發布到正式網站（remote）」；local 是本機預覽，不檢查凍結、不改 published_at。"""
    m = _meta(conn, slug)
    remote = getattr(backend, "name", "remote") == "remote"
    if remote and m["published_at"] and not force:
        raise AlreadyPublished(f"{slug} 已在 {m['published_at']:%Y-%m-%d %H:%M} 發布；報表發布後凍結，要覆蓋請加 --force")
    statements, info = report_statements(conn, slug)

    def send() -> None:
        ensure_columns(backend)
        backend.execute(statements)   # 第一句是 DELETE，整批重送結果相同
    with_retry(send, f"發布 {slug}")
    if remote:
        conn.execute("UPDATE report.meta SET published_at = now() WHERE slug = %s", (slug,))
        conn.commit()
    return info


def unpublish(conn: psycopg.Connection, backend: Backend, slug: str) -> bool:
    """從 D1 刪掉；回傳 Postgres 是否有這份報表。"""
    with_retry(lambda: backend.execute([("DELETE FROM report_datasets WHERE slug = ?", [slug]),
                                        ("DELETE FROM reports WHERE slug = ?", [slug])]), f"移除 {slug}")
    if getattr(backend, "name", "remote") != "remote":
        return conn.execute("SELECT 1 FROM report.meta WHERE slug = %s", (slug,)).fetchone() is not None
    cur = conn.execute("UPDATE report.meta SET published_at = NULL WHERE slug = %s", (slug,))
    conn.commit()
    return cur.rowcount > 0


def list_reports(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        "SELECT slug, title, kind, as_of_period, published_at, hidden FROM report.meta ORDER BY created_at DESC").fetchall()


# ---------- 模擬選號（sim） ----------

SIM_SCHEMA_FILE = ROOT / "db" / "d1" / "0002_sim.sql"
SIM_ORDER_COLUMNS = ["id", "order_no", "game", "as_of_period", "method", "method_name", "source", "note",
                     "tickets", "cost", "status", "target_period", "prize", "expected_prize",
                     "settled_at", "cancelled_at", "created_at"]
SIM_TICKET_COLUMNS = ["id", "order_id", "game", "as_of_period", "method", "method_name", "ticket_no",
                      "numbers", "extra", "note", "created_at", "target_period", "main_hits", "extra_hit",
                      "tier", "prize", "expected_prize", "settled_at"]
SIM_OVERLAP = dt.timedelta(minutes=10)   # 增量同步往前多送一段，避免交易時間差漏掉（重送是 upsert，不影響結果）


def sim_schema_statements() -> list[Statement]:
    """db/d1/0002_sim.sql 拆成單一 statement（去掉註解，LocalBackend 會把 ? 當參數）。"""
    text = "\n".join(line.split("--", 1)[0] for line in SIM_SCHEMA_FILE.read_text().splitlines())
    return [(s.strip(), []) for s in text.split(";") if s.strip()]


def _conflict(columns: list[str]) -> str:
    return "ON CONFLICT (id) DO UPDATE SET " + ", ".join(f"{c} = excluded.{c}" for c in columns if c != "id")


def _sim_value(col: str, v: Any) -> Any:
    if v is None:
        return None
    if col == "numbers":
        return _json([int(n) for n in v])
    if col == "extra_hit":
        return 1 if v else 0
    if isinstance(v, dt.datetime):
        return v.astimezone(TZ).isoformat(timespec="seconds")
    return to_jsonable(v)


def sync_sim(conn: psycopg.Connection, backend: Backend, full: bool = False) -> dict[str, int]:
    """sim 注單與各注 upsert 到 D1（先建表）。增量：上次同步（sync_state last_sim_sync）之後新增、對獎或取消的；
    full：D1 的 sim 表先清空再全部重送。回傳 {orders: n, tickets: n}。"""
    if conn.execute("SELECT to_regclass('sim.\"order\"')").fetchone()[0] is None:
        raise RuntimeError("Postgres 還沒有 sim schema，先跑 lotto migrate")
    statements = sim_schema_statements()
    prev = None if full else (_state(backend, "last_sim_sync") or {}).get("at")
    since = dt.datetime.fromisoformat(prev) - SIM_OVERLAP if prev else None
    started = conn.execute("SELECT now()").fetchone()[0]
    if full:
        statements += [("DELETE FROM sim_tickets", []), ("DELETE FROM sim_orders", [])]
    orders = conn.execute(
        f"""SELECT {', '.join(SIM_ORDER_COLUMNS)} FROM sim."order"
            WHERE %(since)s::timestamptz IS NULL
               OR greatest(created_at, settled_at, cancelled_at) >= %(since)s::timestamptz ORDER BY id""",
        {"since": since}).fetchall()
    tickets = conn.execute(
        f"""SELECT {', '.join(SIM_TICKET_COLUMNS)} FROM sim.ticket
            WHERE %(since)s::timestamptz IS NULL
               OR greatest(created_at, settled_at) >= %(since)s::timestamptz ORDER BY id""",
        {"since": since}).fetchall()
    conn.rollback()
    o_rows = [[_sim_value(c, v) for c, v in zip(SIM_ORDER_COLUMNS, r)] for r in orders]
    t_rows = [[_sim_value(c, v) for c, v in zip(SIM_TICKET_COLUMNS, r)] for r in tickets]
    statements += multi_insert("sim_orders", SIM_ORDER_COLUMNS, o_rows, _conflict(SIM_ORDER_COLUMNS))
    statements += multi_insert("sim_tickets", SIM_TICKET_COLUMNS, t_rows, _conflict(SIM_TICKET_COLUMNS))
    sent = {"orders": len(o_rows), "tickets": len(t_rows)}
    statements.append(_set_state("last_sim_sync", {"at": started.isoformat(), "sent": sent, "full": full}))
    backend.execute(statements)
    log.info("D1（%s）模擬選號同步：注單 %d、注 %d", backend.name, sent["orders"], sent["tickets"])
    return sent
