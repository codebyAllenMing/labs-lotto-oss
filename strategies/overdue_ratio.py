"""遺漏比策略：選「目前遺漏期數 ÷ 自己的平均間隔」最大的 6 個號碼。第二區用同樣的算法選 1 個。

平均間隔 = 全部期數 ÷ 該號碼出現次數（從沒開過的號碼當作出現 1 次）。
常被說成「比平常晚很多、該出來了」，但開獎為隨機、每期彼此獨立，遺漏比再高機率也一樣；
這個策略是拿來和隨機選號對照用的。
"""

from labs_lotto.lab.base import Pick, extra_counts, main_counts, main_gaps, top

META = {"title": "遺漏比策略（遺漏期數 ÷ 平均間隔）", "games": ["super638", "lotto649"]}
PARAMS = {}


def pick(history, game, params):
    # 遺漏比 = gap ÷ (總期數 ÷ 次數) = gap × 次數 ÷ 總期數；總期數對每個號碼都一樣，
    # 所以直接比 gap × 次數（整數，同分時不會有浮點誤差）。
    pool = range(1, game.main_max + 1)
    counts = main_counts(history)
    gaps = main_gaps(history, game.main_max)
    score = {n: gaps[n] * max(counts.get(n, 0), 1) for n in pool}
    main = top(score, 6, pool)
    extra = None
    if game.extra_zone == "second":
        epool = range(1, game.extra_max + 1)
        ecounts = extra_counts(history)
        last = {}
        for i, e in enumerate(history["extra"]):
            last[int(e)] = i
        total = len(history)
        escore = {n: (total - 1 - last[n] if n in last else total) * max(ecounts.get(n, 0), 1) for n in epool}
        extra = top(escore, 1, epool)[0]
    return Pick(main, extra)
