"""共用 fixture。

需要資料庫的測試一律連 lotto_test（同一個容器裡的獨立 DB），絕不碰正式的 lotto。
建立方式：
  docker exec labs-lotto-postgres-1 createdb -U lotto lotto_test
  docker exec -i labs-lotto-postgres-1 psql -U lotto -d lotto_test < db/migrations/001_init.sql
"""

from __future__ import annotations

import os
from datetime import date, datetime

import psycopg
import pytest

from labs_lotto import cli, config, fetch
from labs_lotto.config import TZ

TEST_DB = "lotto_test"
# lotto_test 每次都補上的欄位（report.meta.hidden、private_datasets），測試寫報表時才不會缺欄位
ADDITIVE_MIGRATIONS = ("005_report_hidden.sql", "006_report_private_datasets.sql")


def _test_url() -> str | None:
    pw = config._read_env_file(config.ROOT / "db" / ".env").get("POSTGRES_PASSWORD")
    return f"postgresql://lotto:{pw}@127.0.0.1:5434/{TEST_DB}" if pw else None


@pytest.fixture
def db_url(monkeypatch):
    url = _test_url()
    if not url:
        pytest.skip("沒有 db/.env，略過需要資料庫的測試")
    assert url.endswith(f"/{TEST_DB}")
    try:
        psycopg.connect(url, connect_timeout=3).close()
    except psycopg.OperationalError as e:
        pytest.skip(f"連不上 {TEST_DB}：{e}")
    monkeypatch.setenv("LOTTO_DATABASE_URL", url)
    with psycopg.connect(url) as c:
        c.execute("TRUNCATE draws, fetch_log CASCADE")
        for f in ADDITIVE_MIGRATIONS:   # 只有 ADD COLUMN IF NOT EXISTS，重複執行無害
            c.execute((config.ROOT / "db" / "migrations" / f).read_text())
    return url


@pytest.fixture
def conn(db_url):
    with psycopg.connect(db_url) as c:
        yield c


@pytest.fixture
def tmp_paths(tmp_path, monkeypatch):
    """raw 檔與 status.json 都導到 tmp_path。"""
    monkeypatch.setattr(fetch, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(cli, "STATUS_FILE", tmp_path / "status.json")
    return tmp_path


def freeze_now(monkeypatch, dt: datetime) -> None:
    """讓 cli 裡的 datetime.now() 回傳固定時間。"""

    class _Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.astimezone(tz) if tz else dt

    monkeypatch.setattr(cli, "datetime", _Frozen)


class FakeClient:
    """取代 fetch.Client：記錄呼叫、不連網路。

    responses: {(game_code, month_date): list[item] 或 Exception}
    沒設定的月份回空陣列。
    """

    instances: list["FakeClient"] = []

    def __init__(self, responses=None):
        self.responses = responses or {}
        self.calls: list[tuple[str, date]] = []
        self.requests = 0
        FakeClient.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def close(self):
        pass

    def fetch_month(self, game, month):
        self.calls.append((game.code, month))
        self.requests += 1
        r = self.responses.get((game.code, month), [])
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture
def fake_client(monkeypatch):
    """回傳一個可設定 responses 的 holder；cli 每次 new Client 都會拿到同一份 responses。"""
    holder = {"responses": {}}
    FakeClient.instances = []
    monkeypatch.setattr(fetch, "Client", lambda: FakeClient(holder["responses"]))

    def calls():
        return [c for inst in FakeClient.instances for c in inst.calls]

    holder["calls"] = calls
    return holder


def make_item(game_code: str, period: int, d: date, main=None, extra=None) -> dict:
    """產生一筆合法的 API item。"""
    if game_code == "super638":
        main = main or [1, 14, 18, 21, 31, 35]
        extra = extra if extra is not None else 1
        prize_keys = ["super638JackpotAssign", "super638NormalAssign"]
    else:
        main = main or [13, 21, 23, 27, 31, 49]
        extra = extra if extra is not None else 19
        prize_keys = ["jackpotAssign", "normalAssign"]
    item = {
        "period": period,
        "lotteryDate": f"{d.isoformat()}T00:00:00",
        "redeemableDate": None,
        "drawNumberSize": [*sorted(main), extra],
        "drawNumberAppear": [*reversed(sorted(main)), extra],
        "totalAmount": 1000,
        "sellAmount": 2000,
    }
    for k in prize_keys:
        item[k] = {"prize": 100, "lastPrize": 0, "winnerCount": 1, "perPrize": 100}
    return item


__all__ = ["FakeClient", "freeze_now", "make_item", "TZ", "os"]


# ---------- 策略框架（lab）用 ----------

@pytest.fixture
def report_conn(conn):
    """lotto_test 連線；前後清掉 report.meta 與 report schema 裡所有表（只在 lotto_test）。"""
    assert conn.info.dbname == TEST_DB

    def _clean():
        conn.rollback()
        tables = [r[0] for r in conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'report' AND tablename <> 'meta'")]
        for t in tables:
            conn.execute(f'DROP TABLE report."{t}"')
        conn.execute("DELETE FROM report.meta")
        conn.commit()

    _clean()
    yield conn
    _clean()


# 合成歷史資料（lab 測試用）
from datetime import timedelta as _td  # noqa: E402

import numpy as _np  # noqa: E402
import pandas as _pd  # noqa: E402


def make_history(game: Game, n: int, seed: int = 1, start: date = date(2015, 1, 5)) -> _pd.DataFrame:
    """n 期隨機開獎（舊到新）：period, draw_date, numbers(list), extra。"""
    rng = _np.random.default_rng(seed)
    rows = []
    for i in range(n):
        if game.extra_zone == "second":
            main = sorted(int(x) for x in rng.choice(_np.arange(1, game.main_max + 1), 6, replace=False))
            extra = int(rng.integers(1, game.extra_max + 1))
        else:
            seven = [int(x) for x in rng.choice(_np.arange(1, game.main_max + 1), 7, replace=False)]
            main, extra = sorted(seven[:6]), seven[6]
        rows.append({"period": 104000001 + i, "draw_date": start + _td(days=3 * i),
                     "numbers": main, "extra": extra})
    return _pd.DataFrame(rows)


def flat_prizes(history: _pd.DataFrame, max_tier: int, amount=lambda t: 1000 * t) -> dict:
    return {(int(p), t): amount(t) for p in history["period"] for t in range(1, max_tier + 1)}


def others(game: Game, exclude, k: int) -> list[int]:
    """1..main_max 裡不在 exclude 的前 k 個號碼。"""
    ex = set(exclude)
    return [n for n in range(1, game.main_max + 1) if n not in ex][:k]


@pytest.fixture(autouse=True)
def _no_real_cloudflare(tmp_path, monkeypatch):
    """所有測試都不能讀到真的 ~/.config/labs-lotto/cloudflare.env（否則 update 會把測試資料同步、發布到正式 D1）。"""
    monkeypatch.setenv("LABS_LOTTO_CLOUDFLARE_ENV", str(tmp_path / "no-such-cloudflare.env"))
    # 同理：不能讀到真的 line.env，否則測試會推 LINE 給使用者
    monkeypatch.setenv("LABS_LOTTO_LINE_ENV", str(tmp_path / "no-such-line.env"))
    monkeypatch.setenv("LABS_LOTTO_SIM_ENV", str(tmp_path / "no-such-sim.env"))
