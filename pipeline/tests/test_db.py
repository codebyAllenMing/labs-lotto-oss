"""upsert 與 fetch_log（連 lotto_test）。"""

from datetime import date

from labs_lotto.games import LOTTO649, SUPER638
from labs_lotto.ingest import log_fetch, parse, upsert

from conftest import make_item


def _counts(conn, game, period):
    q = lambda t: conn.execute(f"SELECT count(*) FROM {t} WHERE game=%s AND period=%s", (game, period)).fetchone()[0]
    return q("draws"), q("draw_numbers"), q("prizes")


def test_upsert_idempotent(conn):
    d = parse(SUPER638, make_item("super638", 115000095, date(2026, 11, 26)))
    assert upsert(conn, [d]) == 1
    assert upsert(conn, [d]) == 0
    assert _counts(conn, "super638", 115000095) == (1, 7, 2)


def test_upsert_overwrites_changed_numbers(conn):
    p, day = 115000095, date(2026, 11, 26)
    upsert(conn, [parse(SUPER638, make_item("super638", p, day, main=[1, 2, 3, 4, 5, 6], extra=1))])
    upsert(conn, [parse(SUPER638, make_item("super638", p, day, main=[7, 8, 9, 10, 11, 12], extra=2))])
    nums = [r[0] for r in conn.execute(
        "SELECT number FROM draw_numbers WHERE game='super638' AND period=%s AND zone='main' ORDER BY number", (p,))]
    assert nums == [7, 8, 9, 10, 11, 12]
    assert conn.execute("SELECT extra FROM draws WHERE period=%s", (p,)).fetchone()[0] == 2
    assert _counts(conn, "super638", p) == (1, 7, 2)


def test_upsert_zones_and_appear_order(conn):
    item = make_item("lotto649", 115000102, date(2026, 11, 3), main=[2, 23, 24, 25, 29, 39], extra=31)
    item["drawNumberAppear"] = [23, 24, 29, 39, 2, 25, 31]
    upsert(conn, [parse(LOTTO649, item)])
    rows = dict(conn.execute(
        "SELECT number, appear_order FROM draw_numbers WHERE game='lotto649' AND zone='main'").fetchall())
    assert rows == {23: 1, 24: 2, 29: 3, 39: 4, 2: 5, 25: 6}
    zone, n, order = conn.execute(
        "SELECT zone, number, appear_order FROM draw_numbers WHERE game='lotto649' AND zone<>'main'").fetchone()
    assert (zone, n, order) == ("special", 31, 7)


def test_super638_second_zone_row(conn):
    upsert(conn, [parse(SUPER638, make_item("super638", 115000001, date(2026, 1, 1), extra=8))])
    assert conn.execute("SELECT zone, number FROM draw_numbers WHERE zone<>'main'").fetchone() == ("second", 8)


def test_upsert_batch_counts_only_new(conn):
    a = parse(SUPER638, make_item("super638", 115000001, date(2026, 1, 1)))
    b = parse(SUPER638, make_item("super638", 115000002, date(2026, 1, 5)))
    assert upsert(conn, [a]) == 1
    assert upsert(conn, [a, b]) == 1


def test_upsert_commits(conn, db_url):
    import psycopg
    upsert(conn, [parse(SUPER638, make_item("super638", 115000001, date(2026, 1, 1)))])
    with psycopg.connect(db_url) as other:
        assert other.execute("SELECT count(*) FROM draws").fetchone()[0] == 1


def test_log_fetch(conn):
    log_fetch(conn, "update", SUPER638, date(2026, 11, 1), False, message="boom")
    assert conn.execute("SELECT command, game, ok, message FROM fetch_log").fetchone() == (
        "update", "super638", False, "boom")
