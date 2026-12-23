import csv
from app.importer import run_import
from app import cases
from .conftest import PRICES, MARKETS

def count(c, t):
    return c.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"]

def test_second_import_preserves_data_and_history(conn):
    obs = conn.execute("SELECT min(obs_id) AS o FROM v_price").fetchone()["o"]
    cid, _ = cases.file_case(conn, obs, "TEST: survives re-import")
    before = (count(conn,"price_observation"), cases.history(conn, obs))
    r = run_import(conn, PRICES, MARKETS)
    assert r["loaded"] == 0 and r["rejected"] == 0 and r["already_present"] == before[0]
    assert (count(conn,"price_observation"), cases.history(conn, obs)) == before

def test_duplicate_and_invalid_rows_are_rejected(conn, tmp_path):
    with open(PRICES, newline="", encoding="utf-8") as f:
        first = next(csv.DictReader(f))
    bad = tmp_path/"bad.csv"
    with open(bad, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, first.keys()); w.writeheader()
        w.writerows([first, first, {**first, "price": "-5"}, {**first, "market_id": "999999"},
                     {**first, "price": "1"}])
    before = count(conn, "price_observation")
    r = run_import(conn, bad, MARKETS)
    assert r["rejected"] == 4 and r["loaded"] == 0
    assert r["reasons"]["duplicate series, market and month in file"] == 2
    assert count(conn, "price_observation") == before
    print(r)
