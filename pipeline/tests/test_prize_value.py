"""獎金估值（lab/data.py 的 prize_value / load_prizes）：「假如我們多一注中了這個獎，這一注拿多少」。

數字都取自正式資料的真實期別（docs/rules.md §1、獎金欄位）。DB 測試用 lotto_test。
"""

from __future__ import annotations

from datetime import date

import pytest

from labs_lotto.games import LOTTO649, SUPER638, jackpot_guarantee
from labs_lotto.ingest import Draw, Prize, upsert
from labs_lotto.lab.data import load_prizes, prize_value

S, L = SUPER638, LOTTO649


def test_guarantee_table():
    assert jackpot_guarantee(S, date(2008, 1, 24)) == 200_000_000
    assert jackpot_guarantee(S, date(2026, 11, 26)) == 200_000_000
    assert jackpot_guarantee(L, date(2007, 1, 2)) == 100_000_000
    assert jackpot_guarantee(L, date(2006, 12, 31)) == 0


def test_jackpot_with_winners_we_split_the_total():
    # 109000060（2020-07-27）威力彩：彩池 591,499,460 + 2,533,447,492 = 31.25 億，2 注各 1,562,473,476 → 我們是第 3 注
    assert prize_value(S, 1, date(2020, 7, 27), 591_499_460, 2_533_447_492, 2, 1_562_473_476) == 3_124_946_952 // 3
    # 104000033（2015-04-23）：30.04 億 1 注獨得 → 我們加入就是 2 注均分
    assert prize_value(S, 1, date(2015, 4, 23), 0, 0, 1, 3_003_638_010) == 1_501_819_005


def test_jackpot_guarantee_is_a_total_shared_by_all_winners():
    # 大樂透 106000010（2017-01-29）：彩池 85,455,449 不到 1 億 → 補到 1 億，3 注各 33,333,333；我們是第 4 注 → 1 億 ÷ 4
    assert prize_value(L, 1, date(2017, 1, 29), 85_455_449, 0, 3, 33_333_333) == 25_000_000
    # 威力彩 113000007（2024-01-22）：彩池 1.38 億、1 注、補到 2 億 → 2 億 ÷ 2
    assert prize_value(S, 1, date(2024, 1, 22), 20_026_882, 117_527_215, 1, 200_000_000) == 100_000_000


def test_no_winner_we_take_the_whole_pool_or_the_guarantee():
    # 113000025（2024-03-25）威力彩頭獎沒人中：彩池 18,983,980 + 138,439,733 = 157,423,713 < 2 億 → 保底 2 億
    assert prize_value(S, 1, date(2024, 3, 25), 18_983_980, 138_439_733, 0, 0) == 200_000_000
    # 同一期貳獎（沒有保底）：2,346,334 + 23,022,824
    assert prize_value(S, 2, date(2024, 3, 25), 2_346_334, 23_022_824, 0, 0) == 25_369_158
    # 大樂透 115000108（2026-11-24）頭獎：prize 18,266,126、last 0、沒人中 → 保底 1 億
    assert prize_value(L, 1, date(2026, 11, 24), 18_266_126, 0, 0, 0) == 100_000_000
    # 貳獎：1,447,924 + 8,275,709
    assert prize_value(L, 2, date(2026, 11, 24), 1_447_924, 8_275_709, 0, 0) == 9_723_633
    # 彩池大於保底就直接用彩池（虛構的 15.5 億彩池）
    assert prize_value(S, 1, date(2018, 11, 1), 50_000_000, 1_500_000_000, 0, 0) == 1_550_000_000


def test_lotto_floating_tiers_3_4_split():
    # 大樂透 115000108 參獎 64 注、每注 24,364 → 24,364 × 64 ÷ 65；肆獎 84 注、每注 11,933
    assert prize_value(L, 3, date(2026, 11, 24), 1_559_303, 0, 64, 24_364) == 24_364 * 64 // 65
    assert prize_value(L, 4, date(2026, 11, 24), 1_002_409, 0, 84, 11_933) == 11_933 * 84 // 85


def test_fixed_tiers_unchanged_when_someone_won():
    assert prize_value(L, 5, date(2026, 11, 24), 4_100_000, 0, 2050, 2000) == 2000
    assert prize_value(L, 8, date(2026, 11, 24), 13_580_000, 0, 33950, 400) == 400
    assert prize_value(S, 3, date(2024, 3, 25), 750_000, 0, 5, 150_000) == 150_000
    # 固定獎項被依比例調降時用實際的 per_prize（大樂透普獎資料裡最低 274）
    assert prize_value(L, 8, date(2010, 1, 1), 0, 0, 100_000, 274) == 274


def test_fixed_tier_without_winners_uses_face_value():
    # 威力彩 114000095（2025-11-27）參獎沒人中：資料 prize = per_prize = 0，舊算法會給 0
    assert prize_value(S, 3, date(2025, 11, 27), 0, 0, 0, 0) == 150_000


def test_tier_not_yet_introduced_is_zero():
    # 大樂透柒獎 2014-09-26 才有、威力彩玖獎 2010-09-09 才有
    assert prize_value(L, 7, date(2014, 9, 23), 0, 0, 0, 0) == 0
    assert prize_value(L, 7, date(2014, 9, 26), 8_000_000, 0, 20_000, 400) == 400
    assert prize_value(S, 9, date(2010, 9, 6), 0, 0, 0, 0) == 0          # 99000071：欄位還是 0
    assert prize_value(S, 9, date(2010, 9, 9), 2_133_800, 0, 21_338, 100) == 100


def _draw(game, period, d, prizes):
    keys = {v: k for k, v in game.tiers.items()}
    nums = [1, 2, 3, 4, 5, 6]
    return Draw(game.code, period, d, None, nums, 7, [*nums, 7], None, None, {},
                [Prize(t, keys[t], prize=p, last_prize=lp, winner_count=w, per_prize=pp) for t, p, lp, w, pp in prizes])


def test_load_prizes_term_end_and_dates(conn):
    """屆末特例：威力彩 102000104（2013-12-30）頭、貳獎全是 0 → 用上一期滾過來的彩池；112000104（2023-12-28）頭獎移到貳獎。"""
    upsert(conn, [
        _draw(S, 102000103, date(2013, 12, 26), [(1, 19_388_636, 0, 0, 0), (2, 2_396_348, 0, 0, 0), (3, 450_000, 0, 3, 150_000)]),
        _draw(S, 102000104, date(2013, 12, 30), [(1, 0, 0, 0, 0), (2, 0, 0, 0, 0), (3, 1_050_000, 0, 7, 150_000)]),
        _draw(S, 112000103, date(2023, 12, 25), [(1, 19_977_287, 175_842_170, 0, 0), (2, 2_469_102, 6_846_015, 0, 0)]),
        _draw(S, 112000104, date(2023, 12, 28), [(1, 0, 0, 0, 0), (2, 234_811_871, 9_315_117, 1, 244_126_988)]),
        _draw(L, 115000108, date(2026, 11, 24), [(1, 18_266_126, 0, 0, 0), (2, 1_447_924, 8_275_709, 0, 0), (7, 8_320_000, 0, 20_800, 400)]),
    ])
    conn.commit()
    s = load_prizes(conn, "super638")
    assert s[(102000103, 1)] == 200_000_000                 # 彩池 1,939 萬 < 保底
    assert s[(102000104, 1)] == 200_000_000                 # 上期滾入 19,388,636，仍是保底
    assert s[(102000104, 2)] == 2_396_348                   # 貳獎沒有保底：用上期滾過來的彩池（下限）
    assert s[(102000104, 3)] == 150_000
    assert s[(112000104, 1)] == 200_000_000                 # 上期彩池 195,819,457 < 2 億
    assert s[(112000104, 2)] == 244_126_988 // 2            # 貳獎已有 1 注：和他均分
    lo = load_prizes(conn, "lotto649")
    assert lo == {(115000108, 1): 100_000_000, (115000108, 2): 9_723_633, (115000108, 7): 400}


@pytest.mark.parametrize("game", [S, L])
def test_every_tier_has_a_rule(game):
    n = max(game.tiers.values())
    assert set(game.floating_tiers) | set(game.fixed_prizes) == set(range(1, n + 1))
    assert not set(game.floating_tiers) & set(game.fixed_prizes)
