"""報表清單（pipeline/report_plan.toml）：哪些報表做了、哪些落後，以及每期開獎後的自動重跑與發布。

一個「系列」= 策略＋彩種＋參數。系列的每一版是某個截至期別的報表（report.meta 的一列）。
- status：每個系列最新一版截至哪一期、發布了沒、落後最新一期幾期。
- refresh：落後的系列用最新一期重跑；有 backend 就發布，並把同系列的舊版從 D1 移除（Postgres 保留）。
"""

from __future__ import annotations

import json
import logging
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psycopg

from ..config import ROOT
from ..d1 import describe_error, is_transient, with_retry
from ..games import GAMES
from . import data, runner

log = logging.getLogger(__name__)

PLAN_FILE = ROOT / "pipeline" / "report_plan.toml"
RUNS, SEED = 100, 20260101


@dataclass
class Item:
    strategy: str
    game: str
    overrides: dict[str, Any] = field(default_factory=dict)
    stage: int = 1

    @property
    def label(self) -> str:
        p = " ".join(f"{k}={v}" for k, v in self.overrides.items())
        return f"{self.strategy}{' ' + p if p else ''}"


@dataclass
class Status:
    item: Item
    title: str | None = None
    slug: str | None = None          # 最新一版
    as_of: int | None = None
    published_at: Any = None
    latest: int | None = None        # 這個彩種最新一期
    behind: int | None = None        # 最新一版之後又開了幾期（None = 從沒跑過）
    error: str | None = None

    @property
    def needs_run(self) -> bool:
        return self.error is None and (self.as_of is None or (self.latest is not None and self.as_of < self.latest))

    @property
    def needs_publish(self) -> bool:
        return self.error is None and not self.needs_run and self.published_at is None


def load_plan(path: Path | None = None, games: list[str] | None = None) -> list[Item]:
    raw = tomllib.loads((path or PLAN_FILE).read_text())
    items = []
    for r in raw.get("report", []):
        for g in r.get("games", list(GAMES)):
            if games and g not in games:
                continue
            items.append(Item(r["strategy"], g, dict(r.get("params", {})), int(r.get("stage", 1))))
    return items


def _full_params(item: Item) -> tuple[dict, str]:
    st = runner.load(item.strategy)
    runner.check_defaults(st)
    params = st.defaults | runner.strategy_overrides(st.kind, item.overrides)
    if st.kind == "backtest":
        params |= {"runs": RUNS, "seed": SEED}
    return json.loads(json.dumps(params)), st.kind


def _norm(p: dict) -> dict:
    """數字參數一律比數值（toml 的 10 和 PARAMS 的 10.0、字串 '10' 視為同一個）。"""
    out = {}
    for k, v in p.items():
        try:
            out[k] = float(v)
        except (TypeError, ValueError):
            out[k] = str(v)
    return out


def status(conn: psycopg.Connection, items: list[Item]) -> list[Status]:
    latest = {g: data.latest_period(conn, g) for g in {i.game for i in items}}
    out = []
    for it in items:
        s = Status(it, latest=latest[it.game])
        try:
            want, _ = _full_params(it)
        except Exception as e:  # 策略檔不見、語法錯誤
            s.error = f"{type(e).__name__}: {e}"
            out.append(s)
            continue
        rows = conn.execute(
            """SELECT slug, title, as_of_period, published_at, params FROM report.meta
               WHERE source = %s AND game = %s ORDER BY as_of_period DESC, created_at DESC""",
            (f"strategies/{it.strategy}.py", it.game)).fetchall()
        for slug, title, as_of, published, params in rows:
            p = params if isinstance(params, dict) else json.loads(params or "{}")
            if _norm(p) == _norm(want):
                s.slug, s.title, s.as_of, s.published_at = slug, title, as_of, published
                break
        if s.as_of is not None and s.latest is not None:
            s.behind = conn.execute("SELECT count(*) FROM draws WHERE game = %s AND period > %s",
                                    (it.game, s.as_of)).fetchone()[0]
        out.append(s)
    return out


def display_name(st: Status) -> str:
    """給人看的名稱：報表標題（去掉「｜彩種｜截至」）＋參數；還沒跑過就用策略名。"""
    name = (st.title or "").split("｜")[0].strip() or st.item.strategy
    p = " ".join(f"{k}={v}" for k, v in st.item.overrides.items())
    return f"{name}{'（' + p + '）' if p else ''}"


def retire_older(conn: psycopg.Connection, backend, st: Status) -> list[str]:
    """同系列比最新一版舊、還在網站上的版本：從 D1 移除，Postgres 記 retired_at（published_at 不動，仍是凍結狀態）。"""
    want, _ = _full_params(st.item)
    rows = conn.execute(
        """SELECT slug, params FROM report.meta
           WHERE source = %s AND game = %s AND as_of_period < %s AND published_at IS NOT NULL AND retired_at IS NULL""",
        (f"strategies/{st.item.strategy}.py", st.item.game, st.as_of)).fetchall()
    gone = []
    for slug, params in rows:
        p = params if isinstance(params, dict) else json.loads(params or "{}")
        if _norm(p) != _norm(want):
            continue
        with_retry(lambda s=slug: backend.execute([("DELETE FROM report_datasets WHERE slug = ?", [s]),
                                                   ("DELETE FROM reports WHERE slug = ?", [s])]), f"移除舊版 {slug}")
        conn.execute("UPDATE report.meta SET retired_at = now() WHERE slug = %s", (slug,))
        conn.commit()
        gone.append(slug)
    return gone


def refresh(conn: psycopg.Connection, items: list[Item], backend=None, dry_run: bool = False) -> dict[str, list]:
    """落後的系列用最新一期重跑；backend 不是 None 就發布並移除舊版。回傳 {ran, published, retired, failed}。

    failed 每筆是 (label, game, 錯誤, 顯示名稱)。上傳網站重試到底仍失敗（網站那頭可能整個掛了）之後，
    其餘報表照樣重跑、但不再發布（每份都重試會拖很久）；它們留在「待發布」，下次 update 或 lotto refresh 補發。"""
    from .. import publish as pub
    result: dict[str, list] = {"ran": [], "published": [], "retired": [], "failed": []}
    site_down: str | None = None
    for stage in sorted({i.stage for i in items}):
        # 每個 stage 重新算狀態：stage 2（排行榜）要看到 stage 1 剛跑完的回測
        for st in status(conn, [i for i in items if i.stage == stage]):
            if st.error:
                result["failed"].append((st.item.label, st.item.game, st.error, display_name(st)))
                continue
            if not st.needs_run and not st.needs_publish:
                continue
            if dry_run:
                result["ran" if st.needs_run else "published"].append((st.item.label, st.item.game, st.latest))
                continue
            try:
                if st.needs_run:
                    overrides = {k: str(v) for k, v in st.item.overrides.items()}
                    slug, _, elapsed = runner.run(conn, st.item.strategy, st.item.game, overrides, st.latest,
                                                  runs=RUNS, seed=SEED)
                    log.info("報表 %s（%s）截至 %s：%.1fs", st.item.label, st.item.game, st.latest, elapsed)
                    result["ran"].append((st.item.label, st.item.game, slug))
                    st.slug, st.as_of = slug, st.latest
                if backend is not None:
                    if site_down:
                        result["failed"].append((st.item.label, st.item.game, f"沒有發布（{site_down}）",
                                                 display_name(st)))
                        continue
                    pub.publish(conn, backend, st.slug)
                    result["published"].append((st.item.label, st.item.game, st.slug))
                    result["retired"] += retire_older(conn, backend, st)
            except Exception as e:
                conn.rollback()
                log.error("報表 %s（%s）失敗：%s", st.item.label, st.item.game, e)
                msg = describe_error(e) if is_transient(e) else f"{type(e).__name__}: {e}"
                result["failed"].append((st.item.label, st.item.game, msg, display_name(st)))
                if backend is not None and is_transient(e):
                    site_down = "網站連線不穩，前一份重試後仍上傳失敗"
    return result


def current_slugs(conn: psycopg.Connection, strategy: str) -> list[str]:
    """某策略目前在網站上的版本（已發布、還沒被新版取代）。"""
    return [r[0] for r in conn.execute(
        """SELECT slug FROM report.meta WHERE source = %s AND published_at IS NOT NULL AND retired_at IS NULL
           ORDER BY game, as_of_period""", (f"strategies/{strategy}.py",)).fetchall()]


def rerun(conn: psycopg.Connection, slug: str, backend=None) -> dict:
    """重跑既有報表（同策略、彩種、參數、截至期別，寫回同一個 slug），有 backend 就強制發布（覆蓋凍結）。

    用途：策略改了 dataset 的切法（例如 ml_predict 把「下一期第一名」從 score_second 移到 next_second_top），
    要讓網站上現有的版本也套用。計算和種子都一樣，數字不變，只是重新整理。
    - published_at：發布到 remote → 現在；只到 local 或不發布 → 保留原值（remote 上仍是原本那一版）。
    - 已被新版取代（retired_at）的版本不發布到 remote，免得舊版又回到網站。
    回傳 {slug, strategy, game, as_of, published: backend 名稱或 None, private: [...]}。"""
    from .. import publish as pub
    row = conn.execute(
        """SELECT source, game, kind, params, as_of_period, published_at, retired_at FROM report.meta WHERE slug = %s""",
        (slug,)).fetchone()
    if not row:
        raise pub.NotFound(f"report.meta 沒有 {slug}")
    source, game, kind, params, as_of, published_at, retired_at = row
    if not (source or "").startswith("strategies/") or as_of is None or game is None:
        raise ValueError(f"{slug} 不是由策略產生的報表（source={source}），不能重跑")
    remote = backend is not None and getattr(backend, "name", "remote") == "remote"
    if remote and retired_at is not None:
        raise ValueError(f"{slug} 已被新版取代（{retired_at:%Y-%m-%d %H:%M}），不重新發布到 remote")
    name = source.removeprefix("strategies/").removesuffix(".py")
    params = dict(params if isinstance(params, dict) else json.loads(params or "{}"))
    runs, seed = RUNS, SEED
    if kind == "backtest":
        runs, seed = int(params.pop("runs", RUNS)), int(params.pop("seed", SEED))
    overrides = {k: str(v) for k, v in params.items()}
    runner.run(conn, name, game, overrides, int(as_of), runs=runs, seed=seed, overwrite=True, expect_slug=slug)
    conn.execute("UPDATE report.meta SET published_at = %s WHERE slug = %s", (published_at, slug))
    conn.commit()
    info = {"slug": slug, "strategy": name, "game": game, "as_of": int(as_of), "published": None, "private": []}
    if backend is not None:
        res = pub.publish(conn, backend, slug, force=True)
        info["published"], info["private"] = getattr(backend, "name", "?"), res["private"]
    return info
