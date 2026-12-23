"""pg_dump + pg_restore into a second database, then compare. Uses PG* variables.
usage: PGDATABASE=price_monitor python -m scripts.backup_restore"""
import os, subprocess
from app import db, cases

src = os.environ.get("PGDATABASE", "price_monitor")
dst = src + "_restored"
subprocess.run(["pg_dump", "-Fc", "-f", "backup.dump", src], check=True)
subprocess.run(["dropdb", "--if-exists", dst], check=True)
subprocess.run(["createdb", dst], check=True)
subprocess.run(["pg_restore", "--exit-on-error", "-d", dst, "backup.dump"], check=True)

def snapshot(name):
    with db.connect(f"dbname={name}") as c:
        counts = {t: c.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] for t in
                  ("market","commodity","price_observation","import_run","import_rejection",
                   "review_case","case_audit","monthly_series_summary")}
        return counts, cases.history(c)

a, b = snapshot(src), snapshot(dst)
for t in a[0]:
    print(f"{t:24} source={a[0][t]:>7} restored={b[0][t]:>7}")
print("review history rows:", len(a[1]), "identical:", a[1] == b[1])
print("all counts identical:", a[0] == b[0])
