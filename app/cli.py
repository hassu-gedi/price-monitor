"""Command line interface:  python -m app.cli --help"""
import argparse, sys
from datetime import date
import psycopg
from . import db, cases

def month(s):
    y, m = s.split("-")
    return date(int(y), int(m), 1)

def show(rows):
    if not rows:
        print("(no rows)"); return
    cols = list(rows[0])
    cells = [["-" if r[c] is None else str(r[c]) for c in cols] for r in rows]
    width = [max(len(c), *(len(x[i]) for x in cells)) for i, c in enumerate(cols)]
    for line in [cols, ["-" * w for w in width], *cells]:
        print("  ".join(v.ljust(w) for v, w in zip(line, width)))

def parser():
    series = argparse.ArgumentParser(add_help=False)   # defaults = Section A, group 4
    series.add_argument("--commodity", type=int, default=96, help="commodity_id (96 = vegetable oil)")
    series.add_argument("--unit", default="L")
    series.add_argument("--pricetype", default="Retail")
    series.add_argument("--currency", default="ETB")
    series.add_argument("--flags", nargs="+", default=["actual"])
    series.add_argument("--start", type=month, default=date(2025, 1, 1))
    series.add_argument("--end", type=month, default=date(2025, 12, 1))
    p = argparse.ArgumentParser(prog="price-monitor")
    sub = p.add_subparsers(dest="cmd", required=True)
    add = lambda n: sub.add_parser(n, parents=[series])
    add("history").add_argument("--market", type=int, default=479)
    for n in ("compare", "rule"):
        s = add(n)
        s.add_argument("--market-a", type=int, default=479, help="479 = Yabelo")
        s.add_argument("--market-b", type=int, default=468, help="468 = Wolenchiti")
    s = add("changes")
    s.add_argument("--markets", type=int, nargs="+", default=[479, 468])
    s.add_argument("--threshold", type=float, default=10.0, help="percent")
    add("coverage").add_argument("--area", default="Oromia")
    s = sub.add_parser("file")
    s.add_argument("obs_id", type=int); s.add_argument("reason")
    s.add_argument("--priority", choices=["normal", "high"], default="normal")
    sub.add_parser("queue")
    s = sub.add_parser("resolve")
    s.add_argument("case_id", type=int)
    s.add_argument("decision", choices=["Keep", "Follow up", "Insufficient evidence"])
    s.add_argument("reason")
    sub.add_parser("status").add_argument("--obs", type=int)
    return p

def main(argv=None):
    a = parser().parse_args(argv)
    params = vars(a)
    if "start" in params:
        if a.start > a.end:
            sys.exit("start month is after end month")
    try:
        with db.connect(autocommit=True) as conn:
            if a.cmd == "file":
                cid, new = cases.file_case(conn, a.obs_id, a.reason, a.priority)
                print(f"opened case {cid}" if new else f"observation already has open case {cid}")
            elif a.cmd == "queue":
                show(cases.queue(conn))
            elif a.cmd == "resolve":
                ok = cases.resolve_case(conn, a.case_id, a.decision, a.reason)
                print("resolved" if ok else "not resolved: no open case with that id")
            elif a.cmd == "status":
                show(cases.history(conn, a.obs))
            else:
                print(f"series: commodity {a.commodity}, unit {a.unit}, {a.pricetype}, {a.currency}; "
                      f"flags included: {', '.join(a.flags)}; {a.start:%Y-%m} to {a.end:%Y-%m}")
                if a.cmd == "changes":
                    print(f"large change: at least {a.threshold}% from the previous calendar month")
                rows = db.run(conn, a.cmd, params)
                show(rows)
                if a.cmd == "compare":
                    print(f"\nmatched months: {len(rows)}\nexcluded months:")
                    show(db.run(conn, "compare_excluded", params))
                    print("\ngroup rule (first complete month after each gap):")
                    show(db.run(conn, "rule", params))
                if a.cmd == "rule":
                    print("\nTrace with: history --market 479  and  history --market 468")
    except psycopg.Error as e:
        sys.exit(f"database error: {e.diag.message_primary or e}")

if __name__ == "__main__":
    main()
