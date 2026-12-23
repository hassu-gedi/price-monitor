import threading, time
import psycopg, pytest
from app import db, cases

def obs(conn, n):
    return conn.execute("SELECT obs_id FROM v_price WHERE market_id=468 AND commodity_id=96 "
                        "AND pricetype='Retail' ORDER BY obs_month DESC OFFSET %s LIMIT 1", (n,)).fetchone()["obs_id"]

def audits(conn, cid):
    return conn.execute("SELECT count(*) AS n FROM case_audit WHERE case_id=%s", (cid,)).fetchone()["n"]

def test_duplicate_filing_and_queue_order(conn):
    a,_ = cases.file_case(conn, obs(conn,1), "TEST normal, older")
    b,_ = cases.file_case(conn, obs(conn,2), "TEST high", "high")
    assert cases.file_case(conn, obs(conn,1), "TEST again") == (a, False)
    ids = [r["case_id"] for r in cases.queue(conn)]
    assert ids.index(b) < ids.index(a)

def test_concurrent_resolution(dsn, conn):
    cid,_ = cases.file_case(conn, obs(conn,3), "TEST concurrency")
    result = {}
    with db.connect(dsn) as first, db.connect(dsn, autocommit=True) as second:
        first.execute("UPDATE review_case SET status='resolved', decision='Keep', decision_reason='first' "
                      "WHERE case_id=%s AND status='open'", (cid,))     # not committed yet
        t = threading.Thread(target=lambda: result.update(second=cases.resolve_case(second, cid, "Follow up", "second")))
        t.start(); time.sleep(1)
        assert t.is_alive(), "second attempt should be waiting for the row lock"
        first.commit(); t.join(10)
    assert result["second"] is False and audits(conn, cid) == 1

def test_forced_failure_rolls_back(conn):
    cid,_ = cases.file_case(conn, obs(conn,4), "TEST rollback")
    with pytest.raises(psycopg.errors.DivisionByZero):
        with conn.transaction():
            conn.execute("UPDATE review_case SET status='resolved', decision='Keep', decision_reason='x' WHERE case_id=%s", (cid,))
            assert audits(conn, cid) == 1
            conn.execute("SELECT 1/0")
    assert audits(conn, cid) == 0
    assert conn.execute("SELECT status FROM review_case WHERE case_id=%s", (cid,)).fetchone()["status"] == "open"

def test_manual_sql_is_audited_and_price_unchanged(conn):
    o = obs(conn,5)
    price = lambda: conn.execute("SELECT price FROM price_observation WHERE obs_id=%s",(o,)).fetchone()["price"]
    old = price()
    cid,_ = cases.file_case(conn, o, "TEST manual")
    conn.execute("UPDATE review_case SET status='resolved', decision='Keep', decision_reason='psql' WHERE case_id=%s", (cid,))
    assert audits(conn, cid) == 1 and price() == old
    with pytest.raises(psycopg.errors.RaiseException):
        conn.execute("UPDATE review_case SET decision='Follow up' WHERE case_id=%s", (cid,))
