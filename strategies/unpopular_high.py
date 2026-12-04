"""冷門大號：只選 32 以上的號碼，取其中最久沒開出的 6 個。

很多人用生日選號（1–31），所以 32 以上的號碼比較少人選；如果中了要均分的獎項，
同時中獎的人可能比較少。這只可能影響「中獎時獎金怎麼分」，完全不會改變中獎的機率：
開獎為隨機，每一組號碼開出的機率都一樣，統計不能預測中獎。這個策略是拿來和隨機選號對照用的。

選法（固定規則、不含隨機）：候選號碼是 32 到最大號（大樂透 32–49 共 18 個，威力彩 32–38 只有 7 個），
取遺漏期數最大的 6 個，遺漏相同時號碼小的優先。威力彩第二區沒有生日效應，同樣取最久沒開出的號碼。
"""

from labs_lotto.lab.base import Pick, main_gaps, top

META = {"title": "冷門大號（32 以上）", "games": ["super638", "lotto649"]}
PARAMS = {"min_number": 32}


def pick(history, game, params):
    lo = int(params["min_number"])
    gaps = main_gaps(history, game.main_max)
    main = top(gaps, 6, range(lo, game.main_max + 1))
    extra = None
    if game.extra_zone == "second":
        last = {int(e): i for i, e in enumerate(history["extra"])}
        total = len(history)
        extra_gaps = {n: total - 1 - last[n] if n in last else total for n in range(1, game.extra_max + 1)}
        extra = top(extra_gaps, 1, range(1, game.extra_max + 1))[0]
    return Pick(main, extra)
