"""固定號碼（對照組）：每一期都買同一注（預設 1 2 3 4 5 6，第二區 1）。

開獎為隨機，每一組號碼的中獎機率都一樣，固定買同一注不會比較容易、也不會比較不容易中；
這個策略是拿來當對照組，和電腦隨機選號比較用的。
"""

from labs_lotto.lab.base import Pick

META = {"title": "固定號碼（對照組）", "games": ["super638", "lotto649"]}
PARAMS = {"numbers": "1,2,3,4,5,6", "extra": 1}


def pick(history, game, params):
    raw = params["numbers"]
    if isinstance(raw, str):
        raw = raw.replace(" ", ",").split(",")
    main = sorted(int(n) for n in raw if str(n).strip())
    extra = int(params["extra"]) if game.extra_zone == "second" else None
    return Pick(main, extra)
