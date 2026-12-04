"""台灣彩券公開 API 的抓取。每次請求至少間隔 MIN_INTERVAL 秒，失敗會退避重試。"""

from __future__ import annotations

import json
import logging
import time
from datetime import date

import httpx

from .config import RAW_DIR
from .games import Game

log = logging.getLogger(__name__)

BASE = "https://api.taiwanlottery.com/TLCAPIWeB/Lottery"
MIN_INTERVAL = 1.5
PAGE_SIZE = 50          # 平常一個月 8～10 期，大樂透春節月份 20～21 期，一頁就夠
RETRY_WAITS = (5, 15, 45)


class FetchError(RuntimeError):
    pass


class Client:
    def __init__(self) -> None:
        self._http = httpx.Client(
            timeout=20,
            headers={"User-Agent": "labs-lotto/0.1 (personal research)"},
        )
        self._last = 0.0
        self.requests = 0

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "Client":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _throttle(self) -> None:
        wait = self._last + MIN_INTERVAL - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def _get(self, url: str, params: dict) -> dict:
        last_err: Exception | None = None
        for attempt, backoff in enumerate((0, *RETRY_WAITS)):
            if backoff:
                log.warning("重試 %d/%d（%ss 後）：%s", attempt, len(RETRY_WAITS), backoff, last_err)
                time.sleep(backoff)
            self._throttle()
            self.requests += 1
            try:
                r = self._http.get(url, params=params)
                if r.status_code >= 500 or r.status_code == 429:
                    raise FetchError(f"HTTP {r.status_code}")
                r.raise_for_status()
                body = r.json()
                if body.get("rtCode") not in (0, None):
                    raise FetchError(f"rtCode={body.get('rtCode')} {body.get('rtMsg')}")
                return body
            except (httpx.TransportError, FetchError, ValueError) as e:
                last_err = e
        raise FetchError(f"{url} {params} 失敗：{last_err}")

    def fetch_month(self, game: Game, month: date) -> list[dict]:
        """抓某彩種某月份全部開獎，並把原始回應存到 data/raw/。"""
        ym = f"{month.year:04d}-{month.month:02d}"
        body = self._get(
            f"{BASE}/{game.endpoint}",
            {"period": "", "month": ym, "pageNum": 1, "pageSize": PAGE_SIZE},
        )
        content = body.get("content") or {}
        items = content.get(game.result_key) or []
        total = content.get("totalSize", len(items))
        if total > len(items):
            raise FetchError(f"{game.code} {ym} 有 {total} 筆，超過單頁 {len(items)} 筆")
        save_raw(game, month, body)
        return items


def raw_path(game: Game, month: date):
    return RAW_DIR / game.code / f"{month.year:04d}-{month.month:02d}.json"


def save_raw(game: Game, month: date, body: dict) -> None:
    p = raw_path(game, month)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, ensure_ascii=False))
    tmp.replace(p)


def load_raw(game: Game, month: date) -> list[dict] | None:
    p = raw_path(game, month)
    if not p.exists():
        return None
    body = json.loads(p.read_text())
    return (body.get("content") or {}).get(game.result_key) or []
