"""LINE 推播（LINE Messaging API bot，只推給站主自己）。

金鑰在 ~/.config/labs-lotto/line.env（使用者自己填，chmod 600；可用 LABS_LOTTO_LINE_ENV 覆蓋路徑）：
    LINE_CHANNEL_ACCESS_TOKEN=...   LINE Developers → 你的 provider → Messaging API channel
    LINE_USER_ID=U...               同頻道 Basic settings → Your user ID
沒有這個檔案或欄位是空的就不推（只記 log）。推播失敗只記 log，不影響 update。
token 絕不寫進 log 或訊息。

內容：開獎號碼、頭獎結果與彩池、模擬選號對獎、網站連結；update 有錯誤時另推一則。
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import psycopg

from .games import GAMES, jackpot_guarantee

log = logging.getLogger("labs_lotto")

PUSH_URL = "https://api.line.me/v2/bot/message/push"
SITE = "https://lotto.allenmingstudio.com"
DISCLAIMER = "開獎為隨機，統計不能預測中獎。"
WEEKDAY = "一二三四五六日"
MAX_TEXT = 4900   # LINE 文字訊息上限 5000 字


def env_path() -> Path:
    return Path(os.environ.get("LABS_LOTTO_LINE_ENV", Path.home() / ".config/labs-lotto/line.env"))


def load_env(path: Path | None = None) -> dict[str, str] | None:
    """回傳 {token, user}；檔案不存在或欄位空白回傳 None。"""
    p = path or env_path()
    if not p.exists():
        return None
    vals: dict[str, str] = {}
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        vals[k.strip()] = v.strip().strip('"').strip("'")
    token, user = vals.get("LINE_CHANNEL_ACCESS_TOKEN", ""), vals.get("LINE_USER_ID", "")
    if not token or not user:
        return None
    return {"token": token, "user": user}


def configured() -> bool:
    return load_env() is not None


def push(texts: list[str], env: dict[str, str] | None = None) -> bool:
    """推一或多則文字（一次最多 5 則）。成功回傳 True；失敗只記 log。"""
    env = env or load_env()
    if env is None:
        log.info("沒有設定 %s，不推 LINE", env_path())
        return False
    msgs = [{"type": "text", "text": t[:MAX_TEXT]} for t in texts if t][:5]
    if not msgs:
        return False
    body = json.dumps({"to": env["user"], "messages": msgs}).encode()
    req = urllib.request.Request(PUSH_URL, data=body, method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {env['token']}"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            ok = 200 <= r.status < 300
    except urllib.error.HTTPError as e:
        detail = e.read()[:300].decode(errors="replace")
        log.error("LINE 推播失敗：HTTP %s %s", e.code, detail)
        return False
    except Exception as e:  # 網路問題
        log.error("LINE 推播失敗：%s", type(e).__name__)
        return False
    if ok:
        log.info("LINE 推播 %d 則", len(msgs))
    return ok


# ---------- 訊息內容 ----------

def _pad(n: int) -> str:
    return f"{int(n):02d}"


def _money(v: float) -> str:
    v = float(v)
    if v >= 1e8:
        return f"{v / 1e8:.2f}".rstrip("0").rstrip(".") + " 億"
    if v >= 1e4:
        return f"{v / 1e4:,.0f} 萬"
    return f"{v:,.0f} 元"


def _md(d: date) -> str:
    return f"{d.month}/{d.day}（{WEEKDAY[d.weekday()]}）"


def draw_message(conn: psycopg.Connection, game_code: str, period: int | None = None) -> str | None:
    """一個彩種最新一期（或指定期別）的推播文字。"""
    from .lab.rules import tier_names
    g = GAMES[game_code]
    row = conn.execute(
        "SELECT period, draw_date, numbers, extra FROM draws WHERE game = %s"
        + (" AND period = %s" if period else "") + " ORDER BY period DESC LIMIT 1",
        (game_code, period) if period else (game_code,)).fetchone()
    if not row:
        return None
    period, d, numbers, extra = row
    extra_label = "第二區" if g.extra_zone == "second" else "特別號"
    lines = [f"【{g.name}】第 {period} 期 {_md(d)}",
             f"{' '.join(_pad(n) for n in numbers)}　{extra_label} {_pad(extra)}"]

    jp = conn.execute(
        "SELECT prize, last_prize, winner_count, per_prize FROM prizes WHERE game = %s AND period = %s AND tier = 1",
        (game_code, period)).fetchone()
    if jp:
        prize, last, winners, per = (int(x or 0) for x in jp)
        if winners > 0:
            lines.append(f"頭獎：{winners} 注中，每注 {_money(per)}")
        else:
            pool = prize + last
            floor = jackpot_guarantee(g, d)   # 保底：有人中時頭獎總額至少這麼多（得主均分）
            if floor > pool:
                lines.append(f"頭獎：槓龜，滾入下期（累積 {_money(pool)}，保底 {_money(floor)}）")
            else:
                lines.append(f"頭獎：槓龜，滾入下期（累積約 {_money(pool)}）")

    if conn.execute("SELECT to_regclass('sim.\"order\"')").fetchone()[0] is not None:
        rows = conn.execute(
            """SELECT o.method, o.method_name, sum(o.tickets), sum(o.cost), sum(coalesce(o.prize, 0))
               FROM sim."order" o WHERE o.game = %s AND o.target_period = %s AND o.status = 'settled'
               GROUP BY o.method, o.method_name ORDER BY min(o.id)""", (game_code, period)).fetchall()
        if rows:
            names = tier_names(game_code)
            best = dict(conn.execute(
                """SELECT method, min(tier) FILTER (WHERE tier > 0) FROM sim.ticket
                   WHERE game = %s AND target_period = %s GROUP BY method""", (game_code, period)).fetchall())
            lines.append("")
            lines.append("模擬選號（沒有真的購買彩券）：")
            for method, mname, n, cost, prize in rows:
                t = best.get(method)
                got = f"中{names.get(t, str(t))}，拿回 {_money(prize)}" if t else "沒中"
                lines.append(f"・{mname}：{int(n)} 注 {int(cost)} 元 → {got}")
    lines += ["", f"網站：{SITE}", DISCLAIMER]
    return "\n".join(lines)


def notify_update(conn: psycopg.Connection, new_games: set[str], problems: list[str]) -> None:
    """update 結束時呼叫：有新期別就推開獎；有問題就推一則警告。"""
    if not configured():
        return
    texts = []
    for code in sorted(new_games, key=lambda c: list(GAMES).index(c)):
        try:
            m = draw_message(conn, code)
            if m:
                texts.append(m)
        except Exception as e:
            conn.rollback()
            log.error("LINE 訊息組裝失敗（%s）：%s", code, e)
            problems.append(f"{GAMES[code].name} 開獎訊息組裝失敗")
    if problems:
        texts.append("⚠️ Labs-Lotto 自動更新有問題：\n" + "\n".join(f"・{p}" for p in problems)
                     + "\n\n詳細看 pipeline 主機上的 logs/，或手動 lotto status。")
    if texts:
        push(texts)
