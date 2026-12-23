import psycopg, pytest
from app import cases

def denied(conn, role, sql):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with conn.transaction(force_rollback=True):
            conn.execute(f"SET LOCAL ROLE {role}")
            conn.execute(sql)

def test_analyst_reads_but_cannot_write_reviews(conn):
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE pm_analyst")
        conn.execute("SELECT * FROM review_case").fetchall()
        conn.execute("SELECT * FROM v_price LIMIT 1").fetchall()
    denied(conn, "pm_analyst", "INSERT INTO review_case (obs_id,reason) VALUES (1,'x')")
    denied(conn, "pm_analyst", "UPDATE review_case SET status='resolved'")

def test_reviewer_limits(conn):
    for sql in ("UPDATE price_observation SET price=1", "DELETE FROM price_observation",
                "UPDATE case_audit SET reviewer='x'", "DELETE FROM case_audit",
                "INSERT INTO case_audit(case_id,reviewer,resolved_at,decision,reason) VALUES (1,'x',now(),'Keep','x')"):
        denied(conn, "pm_reviewer", sql)

def test_reviewer_can_file_and_resolve(conn):
    o = conn.execute("SELECT max(obs_id) AS o FROM v_price").fetchone()["o"]
    with conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE pm_reviewer")
        cid,_ = cases.file_case(conn, o, "TEST role")
        assert cases.resolve_case(conn, cid, "Keep", "TEST")

def test_importer_cannot_review(conn):
    denied(conn, "pm_importer", "SELECT * FROM review_case")
