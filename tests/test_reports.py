from datetime import date
from app import db

P = dict(commodity=96, unit="L", pricetype="Retail", currency="ETB", flags=["actual"],
         start=date(2025,1,1), end=date(2025,12,1), market=479, market_a=479, market_b=468,
         markets=[479,468], threshold=10, area="Oromia")

def test_group_rule_on_assigned_data(conn):
    rows = db.run(conn, "rule", P)
    assert [(r["first_complete_month"], r["run_start"], r["run_end"]) for r in rows] == [("2025-04","2025-01","2025-03")]
    assert rows[0]["first_price"] == rows[0]["second_price"] == 280

def test_history_and_comparison_agree(conn):
    h = db.run(conn, "history", P)
    assert len(h) == 12 and [r["month"] for r in h if r["status"]=="missing"] == ["2025-01","2025-02","2025-03"]
    assert len(db.run(conn, "compare", P)) == 9
    assert len(db.run(conn, "compare_excluded", P)) == 3

def test_coverage_keeps_zero_markets(conn):
    rows = db.run(conn, "coverage", P)
    total = conn.execute("SELECT count(*) AS n FROM market WHERE admin1='Oromia'").fetchone()["n"]
    assert len(rows) == total and any(r["months_with_price"] == 0 for r in rows)

def test_edge_additional_missing_months(conn):
    """Edge case on changed data, rolled back afterwards: a second gap and a gap at the end."""
    with conn.transaction(force_rollback=True):
        conn.execute("DELETE FROM price_observation WHERE market_id=468 AND commodity_id=96 "
                     "AND obs_month IN ('2025-08-01','2025-12-01') AND pricetype='Retail'")
        got = [(r["first_complete_month"], r["run_start"], r["run_end"]) for r in db.run(conn, "rule", P)]
        assert got == [("2025-04","2025-01","2025-03"), ("2025-09","2025-08","2025-08")]

def test_edge_no_missing_month_gives_no_result(conn):
    assert db.run(conn, "rule", {**P, "start": date(2025,4,1)}) == []
