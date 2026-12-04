"""分區分散策略：把號碼池 1..N 切成 6 個大小相近的區間，每個區間隨機選 1 個號碼。

威力彩（1–38）：1–7、8–14、15–20、21–26、27–32、33–38。
大樂透（1–49）：1–9、10–17、18–25、26–33、34–41、42–49。

開獎為隨機，每一組號碼開出的機率都一樣，分散選號不會比較容易中獎；
這個策略是拿來和電腦隨機選號對照用的。

隨機是可重現的：亂數種子由策略名稱、「這一期之前有幾期資料」和 pick_seed 參數（預設 0，例如 -p pick_seed=5）決定，
重跑結果相同；亂數和其他隨機型策略彼此獨立。
"""

import numpy as np

from labs_lotto.lab.base import Pick, pick_rng

META = {"title": "分區分散策略（六區各選一個）", "games": ["super638", "lotto649"]}
# pick_seed（預設 0）刻意不列在 PARAMS：列進去會改變已有報表的參數記錄（系列）。
PARAMS = {}


def pick(history, game, params):
    rng = pick_rng("zone_spread", history, params)
    zones = np.array_split(np.arange(1, game.main_max + 1), 6)
    main = [int(rng.choice(z)) for z in zones]
    extra = int(rng.integers(1, game.extra_max + 1)) if game.extra_zone == "second" else None
    return Pick(main, extra)
