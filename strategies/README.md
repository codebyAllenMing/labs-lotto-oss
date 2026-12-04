# 策略

一個策略 = 一個 `.py` 檔。檔名就是策略名稱（`_` 開頭的檔案會被忽略）。

> 開獎為隨機，統計不能預測中獎。這裡的策略只是拿來和「電腦隨機選號」對照、玩玩看。

## 選號型：寫 `pick`，回測交給框架

```python
from labs_lotto.lab.base import Pick, main_counts, top

META = {"title": "熱號策略", "games": ["super638", "lotto649"]}
PARAMS = {"window": 100}          # 預設參數，執行時可用 --param window=50 覆蓋

def pick(history, game, params):  # history：這一期「之前」的所有開獎（DataFrame，舊到新）
    ...
    return Pick(main=[...6 個號碼...], extra=第二區號碼)  # 大樂透不用 extra
```

框架會：每期只用之前的資料選 1 注 → 對獎 → 用當期實際獎金算損益，
同時跑電腦隨機選號 100 組（`--runs` 可改）和理論機率，產出 5 張表、5 張圖：
總覽、累積損益、各獎項次數、中幾個號碼分布、每期選號明細。

## 自由型：寫 `build`，想算什麼都可以

```python
from labs_lotto.lab.base import Report

def build(ctx):  # ctx.conn（Postgres）、ctx.game、ctx.params、ctx.history、ctx.as_of
    df = ...
    return Report(datasets={"名稱": df}, charts=[{"title": ..., "dataset": "名稱", "option": {ECharts 設定}}])
```

`option` 是 ECharts 設定，用 `encode` 指定欄位，資料會自動帶入 `dataset`。
要顯示成表格就寫 `{"title": ..., "dataset": ..., "type": "table"}`。

charts 的其他寫法：

- **段落標題**：`{"type": "section", "title": "第一區（1–38 選 6）"}`，在圖表之間插一個整列寬的小標題，不用 dataset。
  有兩個以上時，網頁最上面會列出「本頁段落」連結。用了段落標題的報表，網頁照 charts 的順序顯示，不會把總覽表移到最前面、明細移到最後面。
- **高度**：`"height": 520, "heightCompact": 320`（px，桌面／手機），沒寫用 440／290。
- **主題色**：series 的 `"itemStyle": {"color": "token:accent"}`，可用的名稱見 `web/src/theme/tokens.ts`（`accent`、`accent2`、`ink`、`ink2`、`muted`…），深淺色模式自動切換。
  只有 `itemStyle.color` 會轉換（折線的線色跟著它）；`lineStyle.color` 寫 `token:` 不會轉換。不寫顏色時，網頁依系列名稱配色：名稱有「策略」或「實際」→ 洋紅，「隨機」→ 灰，「理論」→ 墨。

## 隱藏報表

`META` 加 `"hidden": True`：報表照常寫進 `report.meta`（`hidden = true`）、照常發布，
但網站的報表清單、首頁都不列，排行榜也不算，公開 API 也拿不到（404）。只有站主登入後從 `/x/<代號>` 打開，代號登記在 `web/functions/api/[[route]].ts` 的站主 API（`/api/private/hidden`），不在公開的前端程式裡。

`META` 加 `"private_datasets": ["next_main", ...]`：列出的資料集（方法對下一期的輸出）發布時標成私有，公開 API 會拿掉它們和引用它們的圖表，只有站主專區 `/me/reports/<slug>` 看得到。同一份報表一定要附往前驗證成績（公開）。
這只是不顯眼，不是保密，知道網址就能看。

## 執行

```bash
cd pipeline
uv run lotto lab list
uv run lotto lab run hot_numbers -g super638
uv run lotto lab run hot_numbers -g lotto649 --param window=50 --as-of 115000100
```

結果寫進 Postgres 的 `report.<slug>__<表>`，並登記在 `report.meta`。
確認後用 `uv run lotto publish <slug>` 發布到網站（發布後就凍結，不會自動重算）。

要每期自動更新：把策略加進 `pipeline/report_plan.toml`。之後每期開獎，`lotto update` 會用最新一期重跑並發布，
網站上同系列的舊版會被換掉（Postgres 保留）。`uv run lotto plan` 看每個系列做到哪一期。

## 小工具（`labs_lotto.lab.base`）

- `main_counts(history, window)` / `extra_counts(...)`：號碼出現次數
- `main_gaps(history, max_n)`：每個號碼的遺漏期數
- `top(counter, k, pool, reverse=True)`：依次數取前 k 個（`reverse=False` 取最少）
- `pick_rng(name, history, params)`：隨機型選號策略的亂數產生器。種子由策略名稱（crc32）、「這一期之前有幾期」和 `pick_seed` 參數決定，
  可以重現，而且不同策略的亂數彼此獨立（不要自己用 `default_rng(len(history) …)`，否則不同策略會共用同一串亂數、常常選出同一組）。

### 參數名稱的保留字

選號型策略的 `PARAMS` 不能用 `runs`、`seed`：這兩個是回測自己的參數（電腦隨機選號組數、亂數種子），會記在報表參數和 slug 裡。
`--param seed=5` 這類寫法會自動改名成 `pick_seed=5` 交給策略（`runner.strategy_overrides`）；`PARAMS` 裡寫了 `seed` 會直接報錯。
策略自己的種子請用 `params.get("pick_seed", 0)` 讀，預設值不要列進 `PARAMS`（列進去會改變既有報表的參數記錄，plan 會當成新系列）。
