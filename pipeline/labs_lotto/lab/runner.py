"""載入 strategies/*.py 並執行。"""

from __future__ import annotations

import importlib.util
import time
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import psycopg

from ..config import ROOT
from ..games import GAMES
from . import data
from .backtest import run_backtest
from .base import Context, Report
from .store import make_slug, write_report

STRATEGIES_DIR = ROOT / "strategies"

# 回測自己的參數（電腦隨機選號幾組、亂數種子），會記在 report.meta.params 和 slug 裡。
# 選號型策略的參數不能用這兩個名字，否則會被回測的值蓋掉；-p seed=5 這類寫法會改名成 pick_seed=5 交給策略。
BACKTEST_KEYS = ("runs", "seed")


@dataclass
class Strategy:
    name: str
    path: Path
    module: ModuleType

    @property
    def meta(self) -> dict[str, Any]:
        return getattr(self.module, "META", {})

    @property
    def defaults(self) -> dict[str, Any]:
        return dict(getattr(self.module, "PARAMS", {}))

    @property
    def kind(self) -> str:
        if hasattr(self.module, "pick"):
            return "backtest"
        if hasattr(self.module, "build"):
            return "build"
        raise TypeError(f"{self.path.name} 要定義 pick(history, game, params) 或 build(ctx) 其中一個")


def discover() -> list[Path]:
    return sorted(p for p in STRATEGIES_DIR.glob("*.py") if not p.name.startswith("_"))


def load(name: str) -> Strategy:
    path = STRATEGIES_DIR / f"{name.removesuffix('.py')}.py"
    if not path.exists():
        raise FileNotFoundError(f"找不到策略 {path}（可用：{[p.stem for p in discover()]}）")
    spec = importlib.util.spec_from_file_location(f"strategies.{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return Strategy(path.stem, path, mod)


def strategy_overrides(kind: str, overrides: dict[str, Any]) -> dict[str, Any]:
    """選號型策略的參數若和回測撞名（runs／seed），改名成 pick_runs／pick_seed，不會蓋掉回測的值。"""
    if kind != "backtest":
        return dict(overrides)
    return {(f"pick_{k}" if k in BACKTEST_KEYS else k): v for k, v in overrides.items()}


def check_defaults(st: "Strategy") -> None:
    if st.kind == "backtest":
        bad = [k for k in BACKTEST_KEYS if k in st.defaults]
        if bad:
            raise ValueError(f"{st.path.name} 的 PARAMS 不能用 {bad}（和回測撞名），請改成 pick_ 開頭，例如 pick_seed")


def guess(value: str) -> Any:
    """PARAMS 沒宣告的參數：能轉數字就轉。"""
    for cast in (int, float):
        try:
            return cast(value)
        except ValueError:
            pass
    return value


def coerce(value: str, like: Any) -> Any:
    if isinstance(like, bool):
        return value.lower() in ("1", "true", "yes", "y")
    if isinstance(like, int):
        return int(value)
    if isinstance(like, float):
        return float(value)
    return value


def run(conn: psycopg.Connection, name: str, game_code: str, overrides: dict[str, str],
        as_of: int | None = None, runs: int = 100, seed: int = 20260101, overwrite: bool = False,
        expect_slug: str | None = None) -> tuple[str, list[str], float]:
    """expect_slug：重跑既有報表時用；算出來的 slug 不同就在執行前報錯，不會寫到別的 slug。"""
    st = load(name)
    games = st.meta.get("games", list(GAMES))
    if game_code not in games:
        raise ValueError(f"{name} 只支援 {games}")
    game = GAMES[game_code]
    check_defaults(st)
    params = st.defaults
    for k, v in strategy_overrides(st.kind, overrides).items():
        params[k] = coerce(v, params[k]) if k in params else guess(v)
    as_of = as_of or data.latest_period(conn, game_code)
    slug_params = dict(params)
    if st.kind == "backtest":   # runs / seed 不同結果就不同，非預設值時放進 slug
        slug_params |= {"runs": runs, "seed": seed}
    slug = make_slug(name, game_code, as_of, slug_params, {**st.defaults, "runs": 100, "seed": 20260101})
    if expect_slug is not None and slug != expect_slug:
        raise ValueError(f"重跑算出的 slug 是 {slug}，不是 {expect_slug}（參數或截至期別對不上）")
    history = data.load_history(conn, game_code, as_of)

    t0 = time.monotonic()
    if st.kind == "backtest":
        report = run_backtest(game, history, st.module.pick, params, data.load_prizes(conn, game_code),
                              runs=runs, seed=seed, min_history=int(params.get("min_history", 100)))
        record_params = {**params, "runs": runs, "seed": seed}
    else:
        report = st.module.build(Context(conn, game, params, history, as_of))
        if not isinstance(report, Report):
            raise TypeError(f"{name}.build() 要回傳 Report")
        record_params = params
    elapsed = time.monotonic() - t0

    title = f"{st.meta.get('title', name)}｜{game.name}｜截至 {as_of}"
    tables = write_report(conn, slug, title, game_code, report, source=f"strategies/{st.path.name}",
                          kind=st.kind, params=record_params, as_of=as_of, overwrite=overwrite,
                          hidden=bool(st.meta.get("hidden", False)),
                          private_datasets=list(st.meta.get("private_datasets", [])))
    return slug, tables, elapsed
