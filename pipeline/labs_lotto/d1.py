"""寫入 Cloudflare D1（網站的唯讀副本）。

兩種 backend，介面相同：
  execute(statements)  批次執行 [(sql, params), ...]
  query(sql, params)   回傳 list[dict]

- RemoteBackend：D1 HTTP API（POST /accounts/{id}/d1/database/{db}/query），設定讀 ~/.config/labs-lotto/cloudflare.env
- LocalBackend：把參數內嵌成 SQL 檔，交給 `wrangler d1 execute labs-lotto --local`（cwd=web/），本機測試用

D1 限制（https://developers.cloudflare.com/d1/platform/limits/ ，2026-11 查）：
  - 每個 statement 的 SQL 長度上限 100 KB（batch 裡每個 statement 各自計算）
  - 每個 query 的 bound parameters 上限 100
  - 每列（含單一字串 / BLOB）上限 2 MB
  - 每張表欄位上限 100；查詢結果上限 50 MB
程式依此切分：多列 INSERT 每個 statement 的參數 ≤ MAX_PARAMS；大字串（報表資料 JSON）切成
≤ TEXT_CHUNK_CHARS 的片段用 `col = col || ?` 逐段附加，單一 statement 不會超過 100 KB；
單列總大小超過 MAX_ROW_BYTES 直接報錯。遠端一次請求最多 REMOTE_BATCH_STATEMENTS 個 statement、
約 REMOTE_BATCH_BYTES 位元組。
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Protocol

import httpx

from .config import ROOT

log = logging.getLogger(__name__)

DB_NAME = "labs-lotto"
MAX_PARAMS = 100
MAX_STATEMENT_BYTES = 100_000
MAX_ROW_BYTES = 2_000_000
TEXT_CHUNK_CHARS = 25_000           # UTF-8 最壞 3 bytes/字 + 跳脫 → 單段 < 100 KB
REMOTE_BATCH_STATEMENTS = 50
REMOTE_BATCH_BYTES = 800_000
# npx 所在的資料夾：LOTTO_NODE_BIN 可覆蓋（例如排程環境的 PATH 沒有 node 時），否則從 PATH 找
NODE_BIN = Path(os.environ.get("LOTTO_NODE_BIN") or Path(shutil.which("npx") or "npx").parent)
WEB_DIR = ROOT / "web"

Statement = tuple[str, Sequence[Any]]


class D1Error(RuntimeError):
    """transient=True：連線／伺服器一時的問題（5xx、429、回應不是 JSON），值得重試；SQL 錯誤等則不是。"""

    def __init__(self, message: str, transient: bool = False) -> None:
        super().__init__(message)
        self.transient = transient


# 上傳失敗的重試（with_retry）：一輪連試 RETRY_TRIES 次（間隔 RETRY_GAP 秒），整輪都失敗就等 RETRY_WAIT 秒再來一輪，
# 共 RETRY_ROUNDS 輪；還是失敗才當作失敗（2026-12-01 決定：3 次 → 等 1 分鐘 → 3 次 → 等 1 分鐘 → 3 次）。
RETRY_TRIES = 3
RETRY_GAP = 5
RETRY_ROUNDS = 3
RETRY_WAIT = 60


def is_transient(e: BaseException) -> bool:
    return isinstance(e, httpx.TransportError) or (isinstance(e, D1Error) and e.transient)


def describe_error(e: BaseException) -> str:
    """給 log／LINE 看的簡短說明（不含 token 或網址）。"""
    if isinstance(e, httpx.TimeoutException):
        return "連線逾時"
    if isinstance(e, httpx.TransportError):
        return f"連線中斷（{type(e).__name__}）"
    return str(e)[:200]


def with_retry(fn, what: str, *, sleep=None):
    """執行 fn()；遇到一時的連線問題照 RETRY_* 重試。fn 必須可以整個重做（冪等）。

    呼叫端都是「整批 statements 從頭重送」：報表先 DELETE 再 INSERT、開獎與 sim 是 upsert，所以重做結果相同。
    不要包在 RemoteBackend._post 這一層：報表大字串用 `rows = rows || ?` 分段附加，單一批次重送會重複附加。"""
    sleep = sleep or time.sleep
    attempt = 0
    last: BaseException | None = None
    for rnd in range(RETRY_ROUNDS):
        for t in range(RETRY_TRIES):
            attempt += 1
            try:
                return fn()
            except Exception as e:
                if not is_transient(e):
                    raise
                last = e
                log.warning("%s：第 %d 次上傳網站失敗（%s）", what, attempt, describe_error(e))
                if t < RETRY_TRIES - 1:
                    sleep(RETRY_GAP)
        if rnd < RETRY_ROUNDS - 1:
            log.warning("%s：連續 %d 次失敗，等 %d 秒再試", what, RETRY_TRIES, RETRY_WAIT)
            sleep(RETRY_WAIT)
    raise D1Error(f"上傳網站失敗（{describe_error(last)}），試了 {attempt} 次", transient=True) from last


def cloudflare_env_path() -> Path:
    return Path(os.environ.get("LABS_LOTTO_CLOUDFLARE_ENV", Path.home() / ".config/labs-lotto/cloudflare.env"))


def remote_configured() -> bool:
    return cloudflare_env_path().exists()


def _read_env(path: Path) -> dict[str, str]:
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


class Backend(Protocol):
    name: str

    def execute(self, statements: list[Statement]) -> None: ...

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[dict]: ...


# ---------- SQL 組裝工具（兩種 backend 共用） ----------

def literal(v: Any) -> str:
    """把參數轉成 SQLite 字面值（LocalBackend 用；遠端一律用 bound params）。"""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, (int, float)):
        if v != v or v in (float("inf"), float("-inf")):
            return "NULL"
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def inline(sql: str, params: Sequence[Any]) -> str:
    parts = sql.split("?")
    if len(parts) - 1 != len(params):
        raise D1Error(f"參數數量不符：{len(parts) - 1} 個 ? 對 {len(params)} 個參數")
    out = [parts[0]]
    for p, rest in zip(params, parts[1:]):
        out += [literal(p), rest]
    return "".join(out)


def multi_insert(table: str, columns: list[str], rows: Iterable[Sequence[Any]], conflict: str = "") -> list[Statement]:
    """多列 INSERT，依參數上限切成多個 statement。conflict 例：'ON CONFLICT (game, period) DO UPDATE SET ...'。"""
    per_stmt = max(1, MAX_PARAMS // len(columns))
    rows = list(rows)
    placeholder = "(" + ", ".join("?" * len(columns)) + ")"
    out = []
    for i in range(0, len(rows), per_stmt):
        chunk = rows[i:i + per_stmt]
        sql = (f"INSERT INTO {table} ({', '.join(columns)}) VALUES "
               + ", ".join([placeholder] * len(chunk)) + (f" {conflict}" if conflict else ""))
        out.append((sql, [v for r in chunk for v in r]))
    return out


def chunked_text(value: str) -> list[str]:
    if len(value.encode()) > MAX_ROW_BYTES:
        raise D1Error(f"資料 {len(value.encode()):,} bytes 超過 D1 單列上限 {MAX_ROW_BYTES:,}")
    return [value[i:i + TEXT_CHUNK_CHARS] for i in range(0, len(value), TEXT_CHUNK_CHARS)] or [""]


def check_statement(sql: str, params: Sequence[Any]) -> None:
    if len(params) > MAX_PARAMS:
        raise D1Error(f"statement 有 {len(params)} 個參數，超過上限 {MAX_PARAMS}")
    if len(sql.encode()) > MAX_STATEMENT_BYTES:
        raise D1Error(f"statement 長度 {len(sql.encode()):,} bytes 超過上限 {MAX_STATEMENT_BYTES:,}")


# ---------- Remote ----------

class RemoteBackend:
    name = "remote"

    def __init__(self, env_path: Path | None = None, client: httpx.Client | None = None) -> None:
        path = env_path or cloudflare_env_path()
        if not path.exists():
            raise D1Error(f"找不到 {path}（需要 CF_ACCOUNT_ID、CF_API_TOKEN、CF_D1_DATABASE_ID）")
        env = _read_env(path)
        missing = [k for k in ("CF_ACCOUNT_ID", "CF_API_TOKEN", "CF_D1_DATABASE_ID") if not env.get(k)]
        if missing:
            raise D1Error(f"{path} 缺少 {missing}")
        self._url = (f"https://api.cloudflare.com/client/v4/accounts/{env['CF_ACCOUNT_ID']}"
                     f"/d1/database/{env['CF_D1_DATABASE_ID']}/query")
        self._http = client or httpx.Client(timeout=60)
        self._headers = {"Authorization": f"Bearer {env['CF_API_TOKEN']}"}  # 不可 log

    def _post(self, body: dict) -> list[dict]:
        r = self._http.post(self._url, json=body, headers=self._headers)
        try:
            data = r.json()
        except ValueError:
            raise D1Error(f"D1 HTTP {r.status_code}：回應不是 JSON", transient=True)
        if r.status_code >= 400 or not data.get("success", False):
            errs = "; ".join(e.get("message", str(e)) for e in data.get("errors", [])) or f"HTTP {r.status_code}"
            raise D1Error(f"D1 錯誤：{errs}", transient=r.status_code >= 500 or r.status_code == 429)
        return data.get("result") or []

    def execute(self, statements: list[Statement]) -> None:
        batch: list[dict] = []
        size = 0
        for sql, params in statements:
            check_statement(sql, params)
            item = {"sql": sql, "params": list(params)}
            n = len(json.dumps(item, ensure_ascii=False).encode())
            if batch and (len(batch) >= REMOTE_BATCH_STATEMENTS or size + n > REMOTE_BATCH_BYTES):
                self._post({"batch": batch})
                batch, size = [], 0
            batch.append(item)
            size += n
        if batch:
            self._post({"batch": batch})

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[dict]:
        result = self._post({"sql": sql, "params": list(params)})
        return (result[0].get("results") if result else None) or []


# ---------- Local（wrangler） ----------

class LocalBackend:
    name = "local"

    def __init__(self, web_dir: Path = WEB_DIR) -> None:
        if not (web_dir / "wrangler.toml").exists() and not (web_dir / "wrangler.jsonc").exists():
            raise D1Error(f"{web_dir} 還沒建好（找不到 wrangler.toml）；local 模式需要 web/ 與 wrangler")
        self.web_dir = web_dir

    def _wrangler(self, *args: str) -> str:
        env = {**os.environ, "PATH": f"{NODE_BIN}:{os.environ.get('PATH', '')}"}
        cmd = [str(NODE_BIN / "npx"), "--no-install", "wrangler", "d1", "execute", DB_NAME, "--local", *args]
        p = subprocess.run(cmd, cwd=self.web_dir, env=env, capture_output=True, text=True)
        if p.returncode != 0:
            raise D1Error(f"wrangler 失敗（exit {p.returncode}）：{(p.stderr or p.stdout)[-2000:]}")
        return p.stdout

    def execute(self, statements: list[Statement]) -> None:
        if not statements:
            return
        lines = []
        for sql, params in statements:
            check_statement(sql, params)
            lines.append(inline(sql, params) + ";")
        with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False, encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
            path = f.name
        try:
            self._wrangler(f"--file={path}", "--yes")
        finally:
            os.unlink(path)

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[dict]:
        out = self._wrangler(f"--command={inline(sql, params)}", "--json")
        data = json.loads(out)
        return (data[0].get("results") if data else None) or []


def get_backend(target: str | None = None) -> Backend:
    """target：local / remote / None（cloudflare.env 存在就 remote，否則 local）。"""
    target = target or ("remote" if remote_configured() else "local")
    if target == "remote":
        return RemoteBackend()
    if target == "local":
        return LocalBackend()
    raise D1Error(f"不認得的 target：{target}（local / remote）")
