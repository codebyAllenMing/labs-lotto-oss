"""重複上期策略：直接選上一期開出的 6 個號碼（威力彩第二區也選上一期的）。

開獎為隨機，每期彼此獨立，上一期的號碼下一期再開出的機率和其他任何一組號碼一樣；
這個策略是拿來和隨機選號對照用的。
"""

from labs_lotto.lab.base import Pick

META = {"title": "重複上期策略", "games": ["super638", "lotto649"]}
PARAMS = {}


def pick(history, game, params):
    last = history.iloc[-1]
    main = sorted(int(n) for n in last["numbers"])
    extra = int(last["extra"]) if game.extra_zone == "second" else None
    return Pick(main, extra)
