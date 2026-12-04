"""lotto 命令列工具。

  uv run lotto migrate              套用 db/migrations 裡還沒跑過的 SQL
  uv run lotto backfill             回補歷史（已存在的 raw 檔直接重新解析，不打 API）
  uv run lotto update               開獎日更新：只抓缺的期，沒缺就不發請求
  uv run lotto status               各彩種筆數、最新一期、缺漏
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import date, datetime
from typing import Annotated

import psycopg
import typer

from . import fetch, ingest
from .config import ROOT, STATUS_FILE, TZ, database_url
from .games import GAMES, Game

app = typer.Typer(add_completion=False, no_args_is_help=True)
log = logging.getLogger("labs_lotto")

GameOpt = Annotated[list[str] | None, typer.Option("--game", "-g", help="super638 / lotto649，可重複；預設兩個都跑")]


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


def _games(codes: list[str] | None) -> list[Game]:
    if not codes:
        return list(GAMES.values())
    bad = [c for c in codes if c not in GAMES]
    if bad:
        raise typer.BadParameter(f"不認得的彩種：{bad}")
    return [GAMES[c] for c in codes]


def _connect() -> psycopg.Connection:
    return psycopg.connect(database_url(), connect_timeout=10)


def _months(start: date, end: date) -> list[date]:
    out, m = [], start.replace(day=1)
    while m <= end:
        out.append(m)
        m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
    return out


def _ingest_items(conn, game: Game, items: list[dict]) -> tuple[int, int]:
    draws = [ingest.parse(game, it) for it in items]
    return len(draws), ingest.upsert(conn, draws)


@app.callback()
def _main() -> None:
    _setup_logging()


@app.command()
def migrate() -> None:
    """套用 db/migrations/*.sql（依檔名順序，跑過的會跳過）。"""
    with _connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
        # 001 是在 pipeline 之前手動套用的
        if not done and conn.execute("SELECT to_regclass('public.draws')").fetchone()[0]:
            conn.execute("INSERT INTO schema_migrations (name) VALUES ('001_init.sql')")
            done.add("001_init.sql")
        conn.commit()
        for f in sorted((ROOT / "db" / "migrations").glob("*.sql")):
            if f.name in done:
                continue
            log.info("套用 %s", f.name)
            with conn.transaction():
                conn.execute(f.read_text())
                conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
        log.info("migrations 已是最新")


@app.command()
def backfill(
    game: GameOpt = None,
    since: Annotated[str | None, typer.Option(help="YYYY-MM，預設為該彩種最早月份")] = None,
    until: Annotated[str | None, typer.Option(help="YYYY-MM，預設為本月")] = None,
    refetch: Annotated[bool, typer.Option(help="已有 raw 檔也重新向 API 抓")] = False,
) -> None:
    """回補歷史資料。中斷後再跑會接著做；過去月份已有 raw 檔就不再打 API。"""
    today = datetime.now(TZ).date()
    this_month = today.replace(day=1)
    end = date.fromisoformat(f"{until}-01") if until else this_month
    failed = 0
    with _connect() as conn, fetch.Client() as client:
        for g in _games(game):
            start = date.fromisoformat(f"{since}-01") if since else g.first_month
            months = _months(max(start, g.first_month), end)
            log.info("%s：%d 個月（%s ～ %s）", g.name, len(months), months[0], months[-1])
            total_new = 0
            for i, m in enumerate(months, 1):
                items = None if (refetch or m >= this_month) else fetch.load_raw(g, m)
                source = "raw"
                try:
                    if items is None:
                        items = client.fetch_month(g, m)
                        source = "api"
                    rows, new = _ingest_items(conn, g, items)
                    total_new += new
                    if source == "api":
                        ingest.log_fetch(conn, "backfill", g, m, True, rows, new)
                    if i % 12 == 0 or i == len(months):
                        log.info("  %s %s：%d/%d 月，累計新增 %d 期", g.name, m.strftime("%Y-%m"), i, len(months), total_new)
                except Exception as e:  # 一個月失敗不影響其他月份；之後重跑會補
                    failed += 1
                    conn.rollback()
                    log.error("  %s %s 失敗：%s", g.name, m.strftime("%Y-%m"), e)
                    ingest.log_fetch(conn, "backfill", g, m, False, message=str(e)[:500])
        log.info("完成，API 請求 %d 次，失敗 %d 個月", client.requests, failed)
    _print_status()
    if failed:
        raise typer.Exit(1)


def _missing(conn, g: Game, now: datetime) -> tuple[list[date], list[int]]:
    expected = ingest.expected_draw_dates(g, now)
    have = {r[0] for r in conn.execute(
        "SELECT draw_date FROM draws WHERE game = %s AND draw_date >= %s", (g.code, min(expected, default=now.date())))}
    periods = [r[0] for r in conn.execute("SELECT period FROM draws WHERE game = %s", (g.code,))]
    return [d for d in expected if d not in have], ingest.find_period_gaps(periods)


def _gap_months(conn, g: Game, gaps: list[int]) -> set[date]:
    """缺掉的期別落在前後兩期的日期之間，把這段期間的月份都重抓。"""
    months: set[date] = set()
    for p in gaps:
        prev = conn.execute("SELECT max(draw_date) FROM draws WHERE game=%s AND period < %s", (g.code, p)).fetchone()[0]
        nxt = conn.execute("SELECT min(draw_date) FROM draws WHERE game=%s AND period > %s", (g.code, p)).fetchone()[0]
        if prev and nxt:
            months.update(_months(prev, nxt))
    return months


@app.command()
def update(
    game: GameOpt = None,
    force: Annotated[bool, typer.Option(help="今天不是開獎日也照樣檢查並抓取")] = False,
) -> None:
    """開獎日更新：最近 7 天應開獎但沒資料、或期別有跳號，才去抓對應月份。

    排程每天都會啟動；今天不是任何彩種的開獎日（例行星期或 special_draws.toml）就直接結束，不發請求。
    """
    now = datetime.now(TZ)
    report: dict = {"run_at": now.isoformat(timespec="seconds"), "games": {}}
    special = ingest.load_special_dates()
    todays = [g for g in GAMES.values() if ingest.is_draw_day(g, now.date(), special.get(g.code, set()))]
    if not force and not todays:
        log.info("今天（%s）不是開獎日，不抓取", now.date())
        return
    # 只要今天有任一彩種開獎，就檢查所有彩種的缺漏：前一個開獎日延遲的資料隔天就能補，不必等到該彩種下次開獎
    errors = 0
    total_new = 0
    new_games: set[str] = set()
    try:
        conn = _connect()
    except (psycopg.OperationalError, RuntimeError) as e:
        log.error("連不上 Postgres（Docker 可能還沒啟動）：%s", e)
        _write_status({**report, "ok": False, "error": "db: 連不上 Postgres"})   # 細節只進 log：status 會同步到公開網站
        raise typer.Exit(2)

    with conn, fetch.Client() as client:
        for g in _games(game):
            missing_dates, gaps = _missing(conn, g, now)
            months = {ingest.month_of(d) for d in missing_dates} | _gap_months(conn, g, gaps)
            if not months:
                log.info("%s：沒有缺漏，不需要抓", g.name)
            for m in sorted(months):
                try:
                    items = client.fetch_month(g, m)
                    rows, new = _ingest_items(conn, g, items)
                    total_new += new
                    if new:
                        new_games.add(g.code)
                    ingest.log_fetch(conn, "update", g, m, True, rows, new)
                    log.info("%s %s：%d 期，新增 %d", g.name, m.strftime("%Y-%m"), rows, new)
                except Exception as e:
                    errors += 1
                    conn.rollback()
                    log.error("%s %s 失敗：%s", g.name, m.strftime("%Y-%m"), e)
                    ingest.log_fetch(conn, "update", g, m, False, message=str(e)[:500])
            missing_dates, gaps = _missing(conn, g, now)
            latest = conn.execute(
                "SELECT period, draw_date FROM draws WHERE game=%s ORDER BY period DESC LIMIT 1", (g.code,)).fetchone()
            if missing_dates:
                log.warning("%s：仍缺 %s（可能尚未公布、延遲或停開）", g.name, [str(d) for d in missing_dates])
            if gaps:
                log.warning("%s：期別仍有跳號 %s", g.name, gaps[:20])
            report["games"][g.code] = {
                "latest_period": latest[0] if latest else None,
                "latest_date": str(latest[1]) if latest else None,
                "missing_dates": [str(d) for d in missing_dates],
                "period_gaps": gaps[:50],
            }
        log.info("API 請求 %d 次", client.requests)
    report["ok"] = errors == 0
    _write_status(report)
    problems = [f"抓取失敗 {errors} 次"] if errors else []
    problems += _sim_after_update(now)
    problems += _sync_after_update(total_new)
    problems += _refresh_after_update(new_games)
    _notify_after_update(new_games, problems)
    if errors:
        raise typer.Exit(1)


def _sim_after_update(now: datetime) -> list[str]:
    """模擬選號：先對獎，再替各彩種的下一期產生測試組合（已有就略過），D1 同步在 _sync_after_update（開獎之後）。

    每個彩種都檢查（不只有新期別的）：上次失敗或還沒產生的會在這裡補上。失敗只記 log，不影響 update 結束碼。
    """
    from . import d1, publish, sim
    problems: list[str] = []
    try:
        with _connect() as conn:
            if conn.execute("SELECT to_regclass('sim.\"order\"')").fetchone()[0] is None:
                log.info("還沒有 sim schema（lotto migrate），略過模擬選號")
                return []
            # 對獎失敗不能擋住產生：組合要在開獎前寫下，錯過就補不回來（對獎則隨時可以重跑）
            try:
                n = sim.settle(conn)
                if n:
                    log.info("模擬選號：對獎 %d 注", n)
            except Exception as e:
                conn.rollback()
                log.error("模擬選號：對獎失敗（手動：lotto sim settle）：%s", e)
                problems.append("模擬選號對獎失敗")
            for g in GAMES.values():
                try:
                    sim.generate(conn, g.code, now=now)
                except Exception as e:
                    conn.rollback()
                    log.error("模擬選號：%s 產生測試組合失敗：%s", g.name, e)
                    problems.append(f"模擬選號：{g.name} 產生組合失敗")
    except Exception as e:
        log.error("模擬選號失敗（手動：lotto sim settle / generate）：%s", e)
        problems.append("模擬選號失敗")
    return problems


def _sync_after_update(total_new: int) -> list[str]:
    """設定了 cloudflare.env 就做增量同步到 D1；失敗只記 log，不影響 update 結束碼。

    即使這次沒有新期別也會檢查：sync_draws 只送 D1 還沒有的期別，上次同步失敗的資料會在這裡補上。
    """
    from . import d1, publish
    if not d1.remote_configured():
        log.info("沒有 %s，略過 D1 同步", d1.cloudflare_env_path())
        return []
    try:
        with _connect() as conn:
            backend = d1.get_backend("remote")
            d1.with_retry(lambda: publish.sync_draws(conn, backend), "開獎資料同步")
    except Exception as e:
        log.error("D1 同步失敗（下次 update 或手動 lotto sync 會補）：%s", e)
        return [f"開獎資料同步到網站失敗：{d1.describe_error(e)}"]
    # 模擬選號排在開獎之後同步：網站不會出現「已對獎但還看不到開獎號碼」
    try:
        with _connect() as conn:
            if conn.execute("SELECT to_regclass('sim.\"order\"')").fetchone()[0] is not None:
                backend = d1.get_backend("remote")
                d1.with_retry(lambda: publish.sync_sim(conn, backend), "模擬選號同步")
    except Exception as e:
        log.error("模擬選號同步失敗（手動：lotto sim sync --target remote）：%s", e)
        return [f"模擬選號同步到網站失敗：{d1.describe_error(e)}"]
    return []


def _refresh_after_update(new_games: set[str]) -> list[str]:
    """照 report_plan.toml 把落後或還沒發布的報表用最新一期重跑並發布（設定了 cloudflare.env 才做）。

    每次 update 都檢查所有彩種（不只這次有新期別的）：上一次排程失敗的（例如 22:30 上傳網站失敗）
    23:30 那次會自動補；沒有落後的報表時什麼都不做。失敗只記 log，不影響 update 結束碼。
    """
    from . import d1
    from .lab import plan
    if not d1.remote_configured():
        log.info("沒有 %s，報表不自動重跑（手動：lotto refresh）", d1.cloudflare_env_path())
        return []
    try:
        with _connect() as conn:
            res = plan.refresh(conn, plan.load_plan(), d1.get_backend("remote"))
        if any(res.values()):
            log.info("報表自動重跑：跑 %d、發布 %d、移除舊版 %d、失敗 %d",
                     len(res["ran"]), len(res["published"]), len(res["retired"]), len(res["failed"]))
    except Exception as e:
        log.error("報表自動重跑失敗（手動：lotto refresh）：%s", e)
        return [f"報表自動重跑失敗：{d1.describe_error(e)}"]
    return [f"報表失敗：{GAMES[g].name} {name}（{str(err)[:80]}）" for _label, g, err, name in res["failed"][:8]] + (
        [f"另外還有 {len(res['failed']) - 8} 份報表失敗"] if len(res["failed"]) > 8 else [])


def _notify_after_update(new_games: set[str], problems: list[str]) -> None:
    """LINE 推播（有設定 line.env 才推）：新期別的開獎＋模擬選號對獎，以及這次 update 的問題。失敗只記 log。"""
    from . import notify
    if not (new_games or problems) or not notify.configured():
        return
    try:
        with _connect() as conn:
            notify.notify_update(conn, new_games, problems)
    except Exception as e:
        log.error("LINE 推播失敗：%s", e)


def _write_status(report: dict) -> None:
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATUS_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2))


def _print_status() -> None:
    now = datetime.now(TZ)
    with _connect() as conn:
        for g in GAMES.values():
            n, first, last, last_date = conn.execute(
                "SELECT count(*), min(period), max(period), max(draw_date) FROM draws WHERE game=%s", (g.code,)).fetchone()
            missing_dates, gaps = _missing(conn, g, now)
            typer.echo(f"{g.name}（{g.code}）：{n} 期，{first} ～ {last}，最新開獎 {last_date}")
            typer.echo(f"  近 7 天應開未入庫：{[str(d) for d in missing_dates] or '無'}；期別跳號：{gaps[:20] or '無'}")
        from . import sim
        for code, (n, orders, as_of) in sim.open_summary(conn).items():
            typer.echo(f"模擬選號 {GAMES[code].name}：待開獎 {n} 注（{orders} 張注單）"
                       + (f"，截至第 {as_of} 期產生" if as_of else ""))
        row = conn.execute("SELECT run_at, command, game, month, ok, message FROM fetch_log ORDER BY id DESC LIMIT 1").fetchone()
        if row:
            typer.echo(f"最後一次抓取：{row[0]:%Y-%m-%d %H:%M} {row[1]} {row[2]} {row[3]:%Y-%m} {'成功' if row[4] else '失敗：' + (row[5] or '')}")
    # 一、二月提醒：當年春節加開日還沒寫進 special_draws.toml
    if now.month in (1, 2):
        special = ingest.load_special_dates().get("lotto649", set())
        if not any(d.year == now.year for d in special):
            typer.echo(f"⚠ special_draws.toml 還沒有 {now.year} 年大樂透春節加開日期，台彩公布後請補上")
    if STATUS_FILE.exists():
        s = json.loads(STATUS_FILE.read_text())
        typer.echo(f"最後一次 update：{s.get('run_at')} {'正常' if s.get('ok') else '異常'}")


@app.command()
def status() -> None:
    """各彩種筆數、最新一期、缺漏，以及最後一次抓取結果。"""
    _print_status()
    _print_oss_status()


def _print_oss_status() -> None:
    """有 oss/export.py（公開版匯出工具）時，多顯示一行公開版同步狀態；沒有就略過。"""
    import subprocess
    script = ROOT / "oss" / "export.py"
    if not script.exists():
        return
    try:
        r = subprocess.run([sys.executable, str(script), "--status"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return
    if r.returncode == 0 and r.stdout.strip():
        typer.echo(r.stdout.strip())


# ---------- 策略 ----------

lab_app = typer.Typer(no_args_is_help=True, help="策略：strategies/*.py")
app.add_typer(lab_app, name="lab")


@lab_app.command("list")
def lab_list() -> None:
    """列出 strategies/ 裡的策略。"""
    from .lab import runner
    for path in runner.discover():
        try:
            st = runner.load(path.stem)
            typer.echo(f"{path.stem:20} {st.kind:9} {st.meta.get('title', '')}  預設參數 {st.defaults}")
        except Exception as e:
            typer.echo(f"{path.stem:20} 載入失敗：{e}")


@lab_app.command("run")
def lab_run(
    name: Annotated[str, typer.Argument(help="策略名稱（strategies/ 底下的檔名）")],
    game: Annotated[str, typer.Option("--game", "-g", help="super638 / lotto649")] = "super638",
    param: Annotated[list[str] | None, typer.Option("--param", "-p", help="覆蓋參數，例：-p window=50")] = None,
    as_of: Annotated[int | None, typer.Option(help="只用到這一期為止的資料，預設最新一期")] = None,
    runs: Annotated[int, typer.Option(help="電腦隨機選號跑幾組（選號型才有）")] = 100,
    seed: Annotated[int, typer.Option(help="隨機種子，固定才能重現")] = 20260101,
    overwrite: Annotated[bool, typer.Option(help="已發布的報表也覆蓋")] = False,
) -> None:
    """執行策略，結果寫進 report.<slug>__* 與 report.meta。"""
    from .lab import runner
    overrides = {}
    for kv in param or []:
        if "=" not in kv:
            raise typer.BadParameter(f"--param 要寫成 key=value：{kv}")
        k, v = kv.split("=", 1)
        overrides[k.strip()] = v.strip()
    with _connect() as conn:
        slug, tables, elapsed = runner.run(conn, name, game, overrides, as_of, runs, seed, overwrite)
        row = conn.execute("SELECT title, description FROM report.meta WHERE slug = %s", (slug,)).fetchone()
    typer.echo(f"完成（{elapsed:.1f}s）：{row[0]}")
    typer.echo(f"slug：{slug}")
    for t in tables:
        typer.echo(f"  report.{t}")
    if row[1]:
        typer.echo(row[1])
    typer.echo(f"發布到網站：uv run lotto publish {slug}")


@lab_app.command("rerun")
def lab_rerun(
    slugs: Annotated[list[str] | None, typer.Argument(help="要重跑的報表 slug（可多個）")] = None,
    strategy: Annotated[str | None, typer.Option("--strategy", "-s", help="不給 slug 時：這個策略目前在網站上的所有版本")] = None,
    target: Annotated[str, typer.Option("--target", "-t", help="重跑後強制發布到 local / remote（remote 要明確指定）")] = "local",
    no_publish: Annotated[bool, typer.Option("--no-publish", help="只重跑，不發布")] = False,
) -> None:
    """重跑既有報表（同參數、同截至期別、同 slug）並強制發布：策略改了 dataset 切法時，讓網站上的版本也套用。"""
    from . import publish
    from .lab import plan
    if bool(slugs) == bool(strategy):
        raise typer.BadParameter("給 slug，或用 --strategy 指定策略（二擇一）")
    backend = None if no_publish else _backend(target)
    failed = False
    with _connect() as conn:
        todo = slugs or plan.current_slugs(conn, strategy)
        if not todo:
            typer.echo(f"{strategy} 目前沒有已發布的版本")
        for slug in todo:
            try:
                info = plan.rerun(conn, slug, backend)
            except (publish.NotFound, ValueError) as e:
                conn.rollback()
                typer.echo(f"失敗：{slug}：{e}", err=True)
                failed = True
                continue
            where = f"，已強制發布（{info['published']}）" if info["published"] else "（沒有發布）"
            priv = f"；站主專用：{', '.join(info['private'])}" if info["private"] else ""
            typer.echo(f"重跑 {slug}{where}{priv}")
    if failed:
        raise typer.Exit(1)


# ---------- D1（網站） ----------

TargetOpt = Annotated[str | None, typer.Option("--target", "-t", help="local（wrangler 本機）/ remote（Cloudflare）；預設有 cloudflare.env 就 remote")]


def _backend(target: str | None):
    from . import d1
    try:
        return d1.get_backend(target)
    except d1.D1Error as e:
        typer.echo(f"D1 設定有問題：{e}", err=True)
        raise typer.Exit(2)


@app.command()
def sync(
    target: TargetOpt = None,
    full: Annotated[bool, typer.Option(help="全部期別重送（預設只送 D1 還沒有的）")] = False,
) -> None:
    """把開獎資料同步到 D1。"""
    from . import publish
    backend = _backend(target)
    with _connect() as conn:
        sent = publish.sync_draws(conn, backend, full=full)
    typer.echo(f"已同步到 D1（{backend.name}）：" + "，".join(f"{GAMES[k].name} {v} 期" for k, v in sent.items()))


@app.command("publish")
def publish_cmd(
    slug: Annotated[str, typer.Argument(help="報表 slug（lotto reports 可查）")],
    target: TargetOpt = None,
    force: Annotated[bool, typer.Option(help="已發布過也覆蓋")] = False,
) -> None:
    """把一份報表凍結發布到 D1，網站就讀得到。"""
    from . import publish
    backend = _backend(target)
    with _connect() as conn:
        try:
            info = publish.publish(conn, backend, slug, force=force)
        except (publish.AlreadyPublished, publish.NotFound, ValueError) as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(1)
    rows = "，".join(f"{k} {v} 列" for k, v in info["rows"].items())
    typer.echo(f"已發布（{backend.name}）：{info['meta']['title']}（{rows}）")


@app.command()
def unpublish(
    slug: Annotated[str, typer.Argument(help="報表 slug")],
    target: TargetOpt = None,
) -> None:
    """把報表從 D1（網站）拿掉；Postgres 裡的結果表保留。"""
    from . import publish
    backend = _backend(target)
    with _connect() as conn:
        known = publish.unpublish(conn, backend, slug)
    typer.echo(f"已從 D1（{backend.name}）移除 {slug}" + ("" if known else "（report.meta 沒有這份報表）"))


@app.command()
def reports() -> None:
    """列出 report.meta 裡的報表與發布狀態。"""
    from . import publish
    with _connect() as conn:
        rows = publish.list_reports(conn)
    if not rows:
        typer.echo("還沒有報表（用 lotto lab run 產生）")
    for slug, title, kind, as_of, published, hidden in rows:
        state = f"已發布 {published:%Y-%m-%d %H:%M}" if published else "未發布"
        typer.echo(f"{slug:44} {state:22} {kind or '-':9} {title}{'（隱藏）' if hidden else ''}")


@app.command("plan")
def plan_cmd(game: GameOpt = None) -> None:
    """報表清單（pipeline/report_plan.toml）的狀態：每個系列做到哪一期、發布了沒、落後幾期。"""
    from .lab import plan
    with _connect() as conn:
        rows = plan.status(conn, plan.load_plan(games=[g.code for g in _games(game)]))
    todo = 0
    for s in rows:
        name = f"{GAMES[s.item.game].name} {s.item.label}"
        if s.error:
            state = f"錯誤：{s.error}"
        elif s.as_of is None:
            state = "還沒做"
        else:
            pub = "已發布" if s.published_at else "未發布"
            lag = "最新" if not s.behind else f"落後 {s.behind} 期"
            state = f"截至 {s.as_of}  {pub}  {lag}"
        todo += s.needs_run or s.needs_publish or bool(s.error)
        typer.echo(f"{name:34} {state}")
    typer.echo(f"共 {len(rows)} 項，需要處理 {todo} 項" + ("（lotto refresh）" if todo else ""))


@app.command()
def refresh(
    game: GameOpt = None,
    target: TargetOpt = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="只列出會做什麼")] = False,
    no_publish: Annotated[bool, typer.Option("--no-publish", help="只重跑，不發布")] = False,
) -> None:
    """落後的報表用最新一期重跑並發布，同系列舊版從網站移除（Postgres 保留）。update 抓到新期別時會自動做。"""
    from .lab import plan
    backend = None if (no_publish or dry_run) else _backend(target)
    with _connect() as conn:
        res = plan.refresh(conn, plan.load_plan(games=[g.code for g in _games(game)]), backend, dry_run=dry_run)
    verb = "會重跑" if dry_run else "重跑"
    for label, g, x in res["ran"]:
        typer.echo(f"{verb}：{GAMES[g].name} {label} → {x}")
    for label, g, x in res["published"]:
        typer.echo(f"{'會發布' if dry_run else '發布'}：{GAMES[g].name} {label} → {x}")
    for slug in res["retired"]:
        typer.echo(f"舊版從網站移除：{slug}")
    for label, g, err, _name in res["failed"]:
        typer.echo(f"失敗：{GAMES[g].name} {label}：{err}", err=True)
    typer.echo(f"重跑 {len(res['ran'])}、發布 {len(res['published'])}、移除舊版 {len(res['retired'])}、失敗 {len(res['failed'])}")
    if res["failed"]:
        raise typer.Exit(1)



# ---------- 模擬選號（沒有真的購買彩券，只用來測試各方法的結果） ----------

sim_app = typer.Typer(no_args_is_help=True,
                      help="模擬選號：沒有真的購買彩券，只用來測試各方法的結果。開獎為隨機，統計不能預測中獎。")
app.add_typer(sim_app, name="sim")


def _sim_error(e: Exception) -> None:
    typer.echo(str(e), err=True)
    raise typer.Exit(1)


@sim_app.command("add")
def sim_add(
    tickets: Annotated[list[str], typer.Argument(help='一注一個參數，或用逗號分隔，例："03 11 18 22 30 35 + 05"（大樂透不寫 +）')],
    game: Annotated[str, typer.Option("--game", "-g", help="super638 / lotto649")] = "super638",
    note: Annotated[str | None, typer.Option(help="備註")] = None,
) -> None:
    """加一張自己挑的注單（對下一期；下一個開獎日 20:00 截止）。"""
    from . import sim
    texts = [t.strip() for arg in tickets for t in arg.split(",") if t.strip()]
    with _connect() as conn:
        try:
            no = sim.add_user(conn, game, texts, note)
        except sim.SimError as e:
            _sim_error(e)
        order, rows, _ = sim.show(conn, no)
    typer.echo(f"已記錄注單 {no}：{order['tickets']} 注、{order['cost']} 元（虛擬，沒有真的購買彩券），"
               f"截至第 {order['as_of_period']} 期")
    for t in rows:
        typer.echo(f"  {t['ticket_no']}. {sim.fmt_ticket(t['numbers'], t['extra'], game)}")


@sim_app.command("list")
def sim_list(
    game: GameOpt = None,
    show_all: Annotated[bool, typer.Option("--all", help="也列出已對獎、已取消的（最近 50 張）")] = False,
) -> None:
    """列出注單（預設只列待開獎）。"""
    from . import sim
    codes = [g.code for g in _games(game)]
    with _connect() as conn:
        rows = [r for c in codes for r in sim.list_orders(conn, c, include_all=show_all)]
    if not rows:
        typer.echo("沒有待開獎的注單" if not show_all else "還沒有注單")
        return
    typer.echo(f"{'單號':22} {'方法':24} 注數  金額  {'狀態':6} 獎金")
    for r in rows:
        prize = "-" if r["prize"] is None else f"{r['prize']:,}"
        target = f"→{r['target_period']}" if r["target_period"] else ""
        typer.echo(f"{r['order_no']:24} {r['method_name']:20} {r['tickets']:>4} {r['cost']:>5}  "
                   f"{sim.STATUS_TEXT[r['status']]:4} {prize:>8} {target}")


@sim_app.command("show")
def sim_show(order_no: Annotated[str, typer.Argument(help="單號，例 S115000095-GBM")]) -> None:
    """顯示一張注單的各注（對獎後中的號碼用 [ ] 標出）。"""
    from . import sim
    from .lab.rules import tier_names
    with _connect() as conn:
        try:
            order, tickets, draw = sim.show(conn, order_no)
        except sim.SimError as e:
            _sim_error(e)
    game = order["game"]
    typer.echo(f"{order['order_no']}  {GAMES[game].name}  {order['method_name']}的測試組合  "
               f"截至第 {order['as_of_period']} 期  {sim.STATUS_TEXT[order['status']]}")
    if order["note"]:
        typer.echo(f"備註：{order['note']}")
    hit = set(draw["numbers"]) if draw else None
    hit_extra = draw["extra"] if draw and GAMES[game].extra_zone == "second" else None
    if draw:
        typer.echo(f"第 {order['target_period']} 期開獎：{sim.fmt_ticket(draw['numbers'], draw['extra'], game)}"
                   + ("" if GAMES[game].extra_zone == "second" else f"  特別號 {draw['extra']:02d}"))
    names = tier_names(game)
    for t in tickets:
        line = f"  {t['ticket_no']}. {sim.fmt_ticket(t['numbers'], t['extra'], game, hit, hit_extra)}"
        if t["settled_at"]:
            line += f"  中 {t['main_hits']} 個  {names.get(t['tier'], '沒中')}  {t['prize']:,} 元"
        typer.echo(line)
    tail = f"花費 {order['cost']} 元（虛擬）"
    if order["status"] == "settled":
        tail += f"，獎金 {order['prize']:,} 元，損益 {order['prize'] - order['cost']:,} 元，理論期望獎金 {order['expected_prize']:.1f} 元"
    typer.echo(tail)


@sim_app.command("remove")
def sim_remove(order_no: Annotated[str, typer.Argument(help="自己挑的注單單號，例 S115000095-U1")]) -> None:
    """取消自己挑的注單（截止前；資料保留，狀態改成已取消）。"""
    from . import sim
    with _connect() as conn:
        try:
            sim.remove(conn, order_no)
        except sim.SimError as e:
            _sim_error(e)
    typer.echo(f"已取消 {order_no}")


@sim_app.command("generate")
def sim_generate(game: GameOpt = None) -> None:
    """各方法替下一期產生 5 注測試組合（已有就略過）。update 會自動做。"""
    import time
    from . import sim
    with _connect() as conn:
        for g in _games(game):
            t0 = time.monotonic()
            try:
                n = sim.generate(conn, g.code)
            except sim.SimError as e:
                _sim_error(e)
            typer.echo(f"{g.name}：新增 {n} 注（{time.monotonic() - t0:.1f}s）")


@sim_app.command("settle")
def sim_settle(game: GameOpt = None) -> None:
    """已開獎的注單對獎。update 會自動做。"""
    from . import sim
    with _connect() as conn:
        total = sum(sim.settle(conn, g.code) for g in _games(game))
    typer.echo(f"對獎 {total} 注")


@sim_app.command("sync")
def sim_sync(
    target: TargetOpt = None,
    full: Annotated[bool, typer.Option(help="D1 的 sim 表清空後全部重送（預設只送上次之後有變動的）")] = False,
) -> None:
    """把注單同步到 D1。update 會自動做（有 cloudflare.env 時）。"""
    from . import publish
    backend = _backend(target)
    with _connect() as conn:
        sent = publish.sync_sim(conn, backend, full=full)
    typer.echo(f"已同步到 D1（{backend.name}）：注單 {sent['orders']} 張、{sent['tickets']} 注")


if __name__ == "__main__":
    app()
