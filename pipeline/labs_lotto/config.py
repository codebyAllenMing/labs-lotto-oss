"""路徑與連線設定。"""

from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
# 原始 API 回應放在 ref/（參考用，不進 git）
RAW_DIR = ROOT / "ref" / "raw"
STATUS_FILE = DATA_DIR / "status.json"
SPECIAL_DRAWS_FILE = ROOT / "pipeline" / "special_draws.toml"
TZ = ZoneInfo("Asia/Taipei")

# 開獎約 20:30，API 通常 21 點後才有資料；這個時間之前不把「今天」當成應該已有資料
DRAW_READY_HOUR = 21


def _read_env_file(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env


def database_url() -> str:
    """優先用環境變數 LOTTO_DATABASE_URL，否則讀 db/.env 組出本機連線。"""
    if url := os.environ.get("LOTTO_DATABASE_URL"):
        return url
    pw = _read_env_file(ROOT / "db" / ".env").get("POSTGRES_PASSWORD")
    if not pw:
        raise RuntimeError("找不到資料庫密碼：請設定 LOTTO_DATABASE_URL 或 db/.env")
    return f"postgresql://lotto:{pw}@127.0.0.1:5434/lotto"
