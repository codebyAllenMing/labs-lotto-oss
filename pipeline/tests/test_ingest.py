from datetime import datetime

import pytest

from labs_lotto.config import TZ
from labs_lotto.games import LOTTO649, SUPER638
from labs_lotto.ingest import ParseError, expected_draw_dates, find_period_gaps, parse

SUPER_ITEM = {
    "period": 115000095, "lotteryDate": "2026-11-26T00:00:00", "redeemableDate": "2027-02-26T00:00:00",
    "drawNumberSize": [1, 14, 18, 21, 31, 35, 1], "drawNumberAppear": [18, 21, 14, 1, 35, 31, 1],
    "totalAmount": 85937607, "sellAmount": 53800400,
    "super638JackpotAssign": {"prize": 17296010, "lastPrize": 51978878, "winnerCount": 0, "perPrize": 0},
    "super638NormalAssign": {"prize": 2660900, "lastPrize": 0, "winnerCount": 26609, "perPrize": 100},
}
LOTTO_ITEM = {
    "period": 96000001, "lotteryDate": "2007-01-02T00:00:00", "redeemableDate": "2007-04-02T00:00:00",
    "drawNumberSize": [13, 21, 23, 27, 31, 49, 19], "drawNumberAppear": [27, 31, 13, 49, 23, 21, 19],
    "totalAmount": 78269345, "sellAmount": 142307900,
    "jackpotAssign": {"prize": 33898532, "lastPrize": 0, "winnerCount": 0, "perPrize": 0},
}


def test_parse_super638():
    d = parse(SUPER638, SUPER_ITEM)
    assert d.numbers == [1, 14, 18, 21, 31, 35] and d.extra == 1
    assert str(d.draw_date) == "2026-11-26"
    assert [p.tier for p in d.prizes] == [1, 10]


def test_parse_lotto649():
    d = parse(LOTTO649, LOTTO_ITEM)
    assert d.extra == 19 and d.prizes[0].tier == 1


def test_special_must_not_repeat_main():
    bad = {**LOTTO_ITEM, "drawNumberSize": [13, 21, 23, 27, 31, 49, 13], "drawNumberAppear": [27, 31, 13, 49, 23, 21, 13]}
    with pytest.raises(ParseError):
        parse(LOTTO649, bad)


def test_second_zone_range():
    bad = {**SUPER_ITEM, "drawNumberSize": [1, 14, 18, 21, 31, 35, 9], "drawNumberAppear": [18, 21, 14, 1, 35, 31, 9]}
    with pytest.raises(ParseError):
        parse(SUPER638, bad)


def test_unknown_prize_key():
    with pytest.raises(ParseError):
        parse(SUPER638, {**SUPER_ITEM, "mysteryAssign": {"prize": 1}})


def test_period_gaps():
    assert find_period_gaps([114000001, 114000002, 114000004, 115000001]) == [114000003]


def test_expected_dates_respects_ready_hour():
    # 2026-11-26 是週四（威力彩開獎日）
    before = expected_draw_dates(SUPER638, datetime(2026, 11, 26, 20, 0, tzinfo=TZ))
    after = expected_draw_dates(SUPER638, datetime(2026, 11, 26, 21, 30, tzinfo=TZ))
    assert str(before[-1]) == "2026-11-23" and str(after[-1]) == "2026-11-26"
