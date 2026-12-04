from math import comb

import pytest

from labs_lotto.lab.rules import (
    LOTTO649_TIERS, SUPER638_TIERS, theoretical_probs, tier_lookup_array, tier_names, tier_table,
)


def test_super638_official_odds():
    p = theoretical_probs("super638")
    assert round(1 / p[1]) == 22_085_448
    assert round(1 / p[10]) == 18          # 普獎約 1/18
    assert len(p) == 10


def test_lotto649_official_odds():
    p = theoretical_probs("lotto649")
    assert round(1 / p[1]) == 13_983_816
    assert round(1 / p[8]) == 61           # 普獎約 1/61
    assert round(1 / p[7]) == 81           # 柒獎約 1/81
    assert len(p) == 8


def _all_outcomes_super638():
    total = comb(38, 6)
    out = {}
    for m in range(7):
        pm = comb(6, m) * comb(32, 6 - m) / total
        out[(m, 1)] = pm / 8
        out[(m, 0)] = pm * 7 / 8
    return out


def _all_outcomes_lotto649():
    total = comb(49, 6)
    out = {}
    for m in range(7):
        pm = comb(6, m) * comb(43, 6 - m) / total
        ps = (6 - m) / 43
        out[(m, 1)] = pm * ps
        out[(m, 0)] = pm * (1 - ps)
    return out


@pytest.mark.parametrize("game,outcomes", [("super638", _all_outcomes_super638), ("lotto649", _all_outcomes_lotto649)])
def test_probabilities_sum_to_one_with_no_prize(game, outcomes):
    all_p = outcomes()
    assert sum(all_p.values()) == pytest.approx(1.0, abs=1e-12)
    table = tier_table(game)
    no_prize = sum(v for k, v in all_p.items() if k not in table)
    assert sum(theoretical_probs(game).values()) + no_prize == pytest.approx(1.0, abs=1e-12)


@pytest.mark.parametrize("game,outcomes", [("super638", _all_outcomes_super638), ("lotto649", _all_outcomes_lotto649)])
def test_tier_probs_match_outcome_sum(game, outcomes):
    all_p = outcomes()
    expect = {}
    for k, t in tier_table(game).items():
        expect[t] = expect.get(t, 0) + all_p[k]
    got = theoretical_probs(game)
    for t, v in expect.items():
        assert got[t] == pytest.approx(v, rel=1e-12)


@pytest.mark.parametrize("game", ["super638", "lotto649"])
def test_lookup_array_matches_table(game):
    lut = tier_lookup_array(game)
    table = tier_table(game)
    assert lut.shape == (7, 2)
    for m in range(7):
        for s in range(2):
            assert lut[m, s] == table.get((m, s), 0)


def test_tier_tables_key_cases():
    assert SUPER638_TIERS[(6, 1)] == 1 and SUPER638_TIERS[(1, 1)] == 10 and SUPER638_TIERS[(3, 0)] == 9
    assert (2, 0) not in SUPER638_TIERS and (0, 1) not in SUPER638_TIERS
    assert LOTTO649_TIERS[(5, 1)] == 2 and LOTTO649_TIERS[(2, 1)] == 7 and LOTTO649_TIERS[(3, 0)] == 8
    assert (2, 0) not in LOTTO649_TIERS


def test_tier_names():
    assert tier_names("super638")[10] == "普獎" and tier_names("super638")[9] == "玖獎"
    assert tier_names("lotto649")[8] == "普獎" and len(tier_names("lotto649")) == 8
