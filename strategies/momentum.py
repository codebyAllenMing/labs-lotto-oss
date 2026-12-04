"""動能策略：選「最近 short 期的出現率 − 最近 long 期的出現率」最大的 6 個號碼。第二區用同樣的算法選 1 個。

也就是近期比長期「升溫」最多的號碼。開獎為隨機，近期出現得多不代表之後會繼續出現；
這個策略是拿來和隨機選號對照用的。
"""

from labs_lotto.lab.base import Pick, extra_counts, main_counts, top

META = {"title": "動能策略（近期升溫）", "games": ["super638", "lotto649"]}
PARAMS = {"short": 10, "long": 100}


def _score(short_counts, long_counts, n_short, n_long, pool):
    # 出現率相減後通分成整數：cs/ns − cl/nl 與 cs×nl − cl×ns 的排序相同，同分時不會有浮點誤差。
    return {n: short_counts.get(n, 0) * n_long - long_counts.get(n, 0) * n_short for n in pool}


def pick(history, game, params):
    n_short = min(params["short"], len(history))
    n_long = min(params["long"], len(history))
    pool = range(1, game.main_max + 1)
    score = _score(main_counts(history, n_short), main_counts(history, n_long), n_short, n_long, pool)
    main = top(score, 6, pool)
    extra = None
    if game.extra_zone == "second":
        epool = range(1, game.extra_max + 1)
        escore = _score(extra_counts(history, n_short), extra_counts(history, n_long), n_short, n_long, epool)
        extra = top(escore, 1, epool)[0]
    return Pick(main, extra)
