"""special_draws.toml：load_special_dates / is_draw_day / expected_draw_dates(special=)。"""

from datetime import date, datetime

import pytest

from labs_lotto import ingest
from labs_lotto.config import SPECIAL_DRAWS_FILE, TZ
from labs_lotto.games import LOTTO649, SUPER638
from labs_lotto.ingest import expected_draw_dates, is_draw_day, load_special_dates


def _toml(tmp_path, body):
    p = tmp_path / "special.toml"
    p.write_text(body)
    return p


def test_range(tmp_path):
    p = _toml(tmp_path, '[[draw]]\ngame = "lotto649"\nfrom = 2026-02-12\nto = 2026-02-15\nreason = "x"\n')
    assert load_special_dates(p) == {"lotto649": {date(2026, 2, d) for d in (12, 13, 14, 15)}}


def test_single_date_and_multiple_games(tmp_path):
    p = _toml(tmp_path, '[[draw]]\ngame = "super638"\ndate = 2026-10-10\n\n'
                        '[[draw]]\ngame = "lotto649"\ndate = 2026-10-11\n\n'
                        '[[draw]]\ngame = "lotto649"\nfrom = 2026-10-11\nto = 2026-10-12\n')
    assert load_special_dates(p) == {"super638": {date(2026, 10, 10)},
                                     "lotto649": {date(2026, 10, 11), date(2026, 10, 12)}}


def test_single_day_range(tmp_path):
    p = _toml(tmp_path, '[[draw]]\ngame = "lotto649"\nfrom = 2026-02-12\nto = 2026-02-12\n')
    assert load_special_dates(p) == {"lotto649": {date(2026, 2, 12)}}


def test_to_before_from_raises(tmp_path):
    p = _toml(tmp_path, '[[draw]]\ngame = "lotto649"\nfrom = 2026-02-15\nto = 2026-02-12\n')
    with pytest.raises(ValueError, match="to 早於 from"):
        load_special_dates(p)


def test_missing_file(tmp_path):
    assert load_special_dates(tmp_path / "nope.toml") == {}


def test_empty_file(tmp_path):
    assert load_special_dates(_toml(tmp_path, "# 只有註解\n")) == {}


def test_repo_file_parses():
    # 專案裡的 special_draws.toml 必須是合法的
    data = load_special_dates(SPECIAL_DRAWS_FILE)
    assert set(data) <= {"lotto649", "super638"}


def test_is_draw_day():
    sun = date(2026, 2, 15)
    assert not is_draw_day(LOTTO649, sun, set())
    assert is_draw_day(LOTTO649, sun, {sun})
    assert is_draw_day(LOTTO649, date(2026, 2, 17), set())        # 週二
    assert not is_draw_day(SUPER638, date(2026, 2, 17), set())
    assert not is_draw_day(SUPER638, date(2007, 12, 31), set())    # 早於最早月份


def test_is_draw_day_reads_toml_when_none(monkeypatch):
    sun = date(2026, 2, 15)
    monkeypatch.setattr(ingest, "load_special_dates", lambda *a, **k: {"lotto649": {sun}})
    assert is_draw_day(LOTTO649, sun)
    assert not is_draw_day(SUPER638, sun)


def test_expected_includes_special_dates():
    # 2026-02-16 週一 22:00，大樂透春節每天開
    special = {date(2026, 2, d) for d in range(12, 17)}
    got = expected_draw_dates(LOTTO649, datetime(2026, 2, 16, 22, 0, tzinfo=TZ), special=special)
    assert [d.day for d in got] == [10, 12, 13, 14, 15, 16]


def test_expected_special_today_before_ready_hour():
    special = {date(2026, 2, 15)}
    got = expected_draw_dates(LOTTO649, datetime(2026, 2, 15, 20, 0, tzinfo=TZ), special=special)
    assert date(2026, 2, 15) not in got


def test_expected_reads_toml_when_none(monkeypatch):
    sun = date(2026, 2, 15)
    monkeypatch.setattr(ingest, "load_special_dates", lambda *a, **k: {"lotto649": {sun}})
    got = expected_draw_dates(LOTTO649, datetime(2026, 2, 15, 22, 0, tzinfo=TZ))
    assert sun in got
