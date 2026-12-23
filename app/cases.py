"""Review workflow. All values are bound parameters."""

def file_case(conn, obs_id, reason, priority="normal"):
    """Return (case_id, created). A second filing returns the existing open case."""
    with conn.transaction():
        for _ in range(3):
            row = conn.execute(
                "INSERT INTO review_case (obs_id, reason, priority) VALUES (%s,%s,%s) "
                "ON CONFLICT (obs_id) WHERE status = 'open' DO NOTHING RETURNING case_id",
                (obs_id, reason, priority)).fetchone()
            if row:
                return row["case_id"], True
            row = conn.execute(
                "SELECT case_id FROM review_case WHERE obs_id = %s AND status = 'open'",
                (obs_id,)).fetchone()
            if row:
                return row["case_id"], False
    raise RuntimeError("could not file the case, try again")

def resolve_case(conn, case_id, decision, reason):
    """True if this call resolved the case. The trigger writes the audit row
    in the same transaction. A concurrent UPDATE waits on the row lock, then
    re-checks status = 'open' and matches nothing."""
    with conn.transaction():
        cur = conn.execute(
            "UPDATE review_case SET status='resolved', decision=%s, decision_reason=%s "
            "WHERE case_id=%s AND status='open'", (decision, reason, case_id))
        return cur.rowcount == 1

def queue(conn):
    return conn.execute(
        "SELECT r.case_id, r.priority, r.opened_at::timestamp(0) AS opened, p.market, "
        "to_char(p.obs_month,'YYYY-MM') AS month, p.price, r.reason "
        "FROM review_case r JOIN v_price p USING (obs_id) WHERE r.status='open' "
        "ORDER BY (r.priority='high') DESC, r.opened_at, r.case_id").fetchall()

def history(conn, obs_id=None):
    return conn.execute(
        "SELECT r.case_id, r.obs_id, r.status, r.priority, r.reason, r.decision, "
        "r.decision_reason, a.reviewer, a.resolved_at::timestamp(0) AS resolved_at "
        "FROM review_case r LEFT JOIN case_audit a USING (case_id) "
        "WHERE %(o)s::bigint IS NULL OR r.obs_id = %(o)s ORDER BY r.case_id",
        {"o": obs_id}).fetchall()
