"""EXPLAIN ANALYZE of the coverage report before and after one index. Run as the owner."""
from datetime import date
from app import db

P = dict(commodity=96, unit="L", pricetype="Retail", currency="ETB", flags=["actual"],
         start=date(2025,1,1), end=date(2025,12,1), area="Oromia")

with db.connect(autocommit=True) as c:
    c.execute("DROP INDEX IF EXISTS idx_obs_series_month")
    out, results = [], []
    for label in ("BEFORE", "AFTER"):
        if label == "AFTER":
            c.execute("CREATE INDEX idx_obs_series_month ON price_observation (commodity_id, obs_month)")
        c.execute("ANALYZE")
        results.append(db.run(c, "coverage", P))
        plan = c.execute("EXPLAIN (ANALYZE, BUFFERS) " + db.QUERIES["coverage"], P).fetchall()
        out += [f"===== {label} =====", *[r["QUERY PLAN"] for r in plan], ""]
    out.append(f"identical results: {results[0] == results[1]} ({len(results[0])} rows)")
    print("\n".join(out))
