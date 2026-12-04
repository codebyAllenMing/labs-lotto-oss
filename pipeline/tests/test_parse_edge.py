"""parse 的各種異常輸入，以及 gap / expected 日期的邊界。"""

from datetime import date, datetime, timezone

import pytest

from labs_lotto.config import TZ
from labs_lotto.games import LOTTO649, SUPER638
from labs_lotto.ingest import ParseError, expected_draw_dates, find_period_gaps, parse

from conftest import make_item


def _with(item, size, appear=None):
    return {**item, "drawNumberSize": size, "drawNumberAppear": appear if appear is not None else size}


S = make_item("super638", 115000095, date(2026, 11, 26))
L = make_item("lotto649", 115000102, date(2026, 11, 3))


# ---------- parse：異常 ----------

@pytest.mark.parametrize("size", [
    [1, 2, 3, 4, 5, 6],            # 只有 6 個
    [1, 2, 3, 4, 5, 6, 7, 8],      # 8 個
])
def test_wrong_count(size):
    with pytest.raises(ParseError, match="不是 7"):
        parse(SUPER638, _with(S, size))


def test_appear_wrong_count():
    with pytest.raises(ParseError):
        parse(SUPER638, _with(S, [1, 2, 3, 4, 5, 6, 1], [1, 2, 3, 4, 5, 6]))


def test_unsorted_main():
    with pytest.raises(ParseError, match="由小到大"):
        parse(SUPER638, _with(S, [2, 1, 3, 4, 5, 6, 1], [2, 1, 3, 4, 5, 6, 1]))


def test_duplicate_main():
    with pytest.raises(ParseError, match="不重複"):
        parse(SUPER638, _with(S, [1, 1, 3, 4, 5, 6, 1]))


@pytest.mark.parametrize("game,size", [
    (SUPER638, [0, 2, 3, 4, 5, 6, 1]),
    (SUPER638, [1, 2, 3, 4, 5, 39, 1]),
    (LOTTO649, [1, 2, 3, 4, 5, 50, 7]),
])
def test_main_out_of_range(game, size):
    item = S if game is SUPER638 else L
    with pytest.raises(ParseError, match="第一區超出"):
        parse(game, _with(item, size))


@pytest.mark.parametrize("game,extra", [(SUPER638, 0), (SUPER638, 9), (LOTTO649, 0), (LOTTO649, 50)])
def test_extra_out_of_range(game, extra):
    item = S if game is SUPER638 else L
    main = item["drawNumberSize"][:6]
    with pytest.raises(ParseError, match="超出 1"):
        parse(game, _with(item, [*main, extra]))


def test_super638_second_zone_may_equal_main():
    # 第二區是獨立號碼池，跟第一區重複是合法的
    d = parse(SUPER638, _with(S, [1, 2, 3, 4, 5, 6, 3]))
    assert d.extra == 3


def test_appear_order_mismatch():
    with pytest.raises(ParseError, match="開出順序"):
        parse(SUPER638, _with(S, [1, 2, 3, 4, 5, 6, 1], [1, 2, 3, 4, 5, 7, 1]))


def test_appear_extra_mismatch():
    with pytest.raises(ParseError, match="開出順序"):
        parse(SUPER638, _with(S, [1, 2, 3, 4, 5, 6, 1], [1, 2, 3, 4, 5, 6, 2]))


def test_string_numbers_are_coerced():
    item = _with(S, [str(n) for n in S["drawNumberSize"]], [str(n) for n in S["drawNumberAppear"]])
    item["period"] = str(item["period"])
    d = parse(SUPER638, item)
    assert d.period == 115000095 and d.numbers == [1, 14, 18, 21, 31, 35]


def test_missing_optional_fields():
    item = {k: v for k, v in S.items() if k not in ("redeemableDate", "sellAmount", "totalAmount")}
    d = parse(SUPER638, item)
    assert d.redeemable_date is None and d.sell_amount is None and d.total_amount is None


def test_missing_required_field():
    item = {k: v for k, v in S.items() if k != "lotteryDate"}
    with pytest.raises(KeyError):
        parse(SUPER638, item)


def test_unknown_assign_key_rejected():
    with pytest.raises(ParseError, match="不認得的獎項"):
        parse(LOTTO649, {**L, "super638JackpotAssign": {"prize": 1}})  # 別的彩種的欄位


def test_non_assign_dict_ignored():
    d = parse(SUPER638, {**S, "someMeta": {"x": 1}})
    assert {p.tier_key for p in d.prizes} == {"super638JackpotAssign", "super638NormalAssign"}


def test_prizes_sorted_by_tier():
    item = dict(S)
    item = {"super638NormalAssign": item.pop("super638NormalAssign"), **item}
    d = parse(SUPER638, item)
    assert [p.tier for p in d.prizes] == [1, 10]


def test_all_known_tiers_map():
    for game in (SUPER638, LOTTO649):
        tiers = sorted(game.tiers.values())
        assert tiers == list(range(1, len(tiers) + 1))


# ---------- find_period_gaps ----------

def test_gaps_empty():
    assert find_period_gaps([]) == []


def test_gaps_across_year_boundary():
    # 114 年最後一期 104，115 年從 1 開始：跨年不算缺
    periods = [114000103, 114000104, 115000001, 115000002]
    assert find_period_gaps([*range(114000001, 114000105), 115000001, 115000002]) == []
    assert find_period_gaps(periods) == []  # 最早那一年從年中開始（backfill --since），前面不算缺


def test_gaps_new_year_missing_first():
    assert find_period_gaps([114000001, 115000002, 115000003]) == [115000001]


def test_gaps_unordered_and_duplicates():
    assert find_period_gaps([115000003, 115000001, 115000001]) == [115000002]


# ---------- expected_draw_dates ----------

def test_expected_month_start():
    # 2026-12-01 週二 22:00：大樂透應有 11/24(二) 11/27(五) 12/01(二)
    got = expected_draw_dates(LOTTO649, datetime(2026, 12, 1, 22, 0, tzinfo=TZ))
    assert [str(d) for d in got] == ["2026-11-24", "2026-11-27", "2026-12-01"]


def test_expected_year_start():
    # 2027-01-01 是週五；威力彩一、四
    got = expected_draw_dates(SUPER638, datetime(2027, 1, 1, 23, 0, tzinfo=TZ))
    assert [str(d) for d in got] == ["2026-12-28", "2026-12-31"]


def test_expected_timezone_boundary():
    # UTC 13:30 = 台北 21:30，今天要算；UTC 12:59 = 台北 20:59，今天不算
    after = expected_draw_dates(SUPER638, datetime(2026, 11, 26, 13, 30, tzinfo=timezone.utc))
    before = expected_draw_dates(SUPER638, datetime(2026, 11, 26, 12, 59, tzinfo=timezone.utc))
    assert after[-1] == date(2026, 11, 26)
    assert before[-1] == date(2026, 11, 23)


def test_expected_utc_previous_day():
    # UTC 2026-11-25 16:30 = 台北 11-26 00:30（週四凌晨，未到 21 點）
    got = expected_draw_dates(SUPER638, datetime(2026, 11, 25, 16, 30, tzinfo=timezone.utc))
    assert got[-1] == date(2026, 11, 23)


def test_expected_before_first_month():
    got = expected_draw_dates(SUPER638, datetime(2008, 1, 3, 22, 0, tzinfo=TZ))
    assert all(d >= date(2008, 1, 1) for d in got)
