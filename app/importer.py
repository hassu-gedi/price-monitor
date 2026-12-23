"""Repeatable import:  python -m app.importer [prices.csv markets.csv]"""
import csv, hashlib, json, sys
from datetime import date
from decimal import Decimal, InvalidOperation
from collections import Counter
from . import db

FLAGS = {"actual", "aggregate", "actual,aggregate"}

def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()

def rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        for line, row in enumerate(csv.DictReader(f), start=2):
            yield line, row

def opt(v):
    return v.strip() if v and v.strip() else None

def number(v, name, required=False):
    if opt(v) is None:
        if required: raise ValueError(f"missing {name}")
        return None
    try:
        n = Decimal(v)
    except InvalidOperation:
        raise ValueError(f"{name} is not a number")
    if not n.is_finite(): raise ValueError(f"{name} is not finite")
    return n

def need(r, *names):
    for n in names:
        if opt(r.get(n)) is None: raise ValueError(f"missing {n}")

def run_import(conn, price_path, market_path):
    rejects = []
    with conn.transaction():
        # one import at a time
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('price_import'))")
        iid = conn.execute(
            "INSERT INTO import_run (price_sha256, market_sha256) VALUES (%s,%s) RETURNING import_id",
            (sha(price_path), sha(market_path))).fetchone()["import_id"]

        markets = {r["market_id"]: r["name"] for r in conn.execute("SELECT market_id,name FROM market")}
        for line, r in rows(market_path):
            try:
                need(r, "market_id", "market", "countryiso3")
                mid = int(r["market_id"])
                if mid in markets:
                    if markets[mid] != r["market"]: raise ValueError("market_id has a different stored name")
                    continue
                lat, lon = number(r["latitude"], "latitude"), number(r["longitude"], "longitude")
                if (lat is not None and abs(lat) > 90) or (lon is not None and abs(lon) > 180):
                    raise ValueError("coordinates out of range")
                conn.execute("INSERT INTO market VALUES (%s,%s,%s,%s,%s,%s,%s)",
                             (mid, r["market"], r["countryiso3"], opt(r["admin1"]), opt(r["admin2"]), lat, lon))
                markets[mid] = r["market"]
            except (ValueError, KeyError) as e:
                rejects.append((market_path, line, str(e), r))

        comm = {r["commodity_id"]: (r["name"], r["category"])
                for r in conn.execute("SELECT * FROM commodity")}
        seen, staged, new_comm = set(), [], []
        for line, r in rows(price_path):
            try:
                need(r, "date", "market_id", "commodity_id", "commodity", "category",
                     "unit", "priceflag", "pricetype", "currency", "price")
                d = date.fromisoformat(r["date"])
                mid, cid = int(r["market_id"]), int(r["commodity_id"])
                if mid not in markets: raise ValueError("unknown market_id")
                if markets[mid] != r["market"]: raise ValueError("market name does not match market_id")
                price = number(r["price"], "price", True)
                if price <= 0: raise ValueError("price must be positive")
                usd = number(r.get("usdprice"), "usdprice")
                if usd is not None and usd < 0: raise ValueError("usdprice is negative")
                if r["priceflag"] not in FLAGS: raise ValueError("unknown priceflag")
                pair = (r["commodity"], r["category"])
                if cid in comm and comm[cid] != pair:
                    raise ValueError("commodity_id has a different name or category")
                key = (mid, cid, d.year, d.month, r["unit"], r["pricetype"], r["currency"])
                if key in seen: raise ValueError("duplicate series, market and month in file")
                seen.add(key)
                if cid not in comm:
                    comm[cid] = pair
                    new_comm.append((cid, *pair))
                staged.append((line, mid, cid, d, r["unit"], r["pricetype"], r["currency"],
                               r["priceflag"], price, usd, json.dumps(r)))
            except (ValueError, KeyError) as e:
                rejects.append((price_path, line, str(e), r))

        with conn.cursor() as cur:
            cur.executemany("INSERT INTO commodity VALUES (%s,%s,%s)", new_comm)
            cur.execute("""CREATE TEMP TABLE stage (line int, market_id int, commodity_id int, obs_date date,
                unit text, pricetype text, currency text, priceflag text, price numeric, usdprice numeric,
                raw jsonb) ON COMMIT DROP""")
            with cur.copy("COPY stage FROM STDIN") as cp:
                for row in staged:
                    cp.write_row(row)
        match = """o.market_id=s.market_id AND o.commodity_id=s.commodity_id AND o.unit=s.unit
                   AND o.pricetype=s.pricetype AND o.currency=s.currency
                   AND o.obs_month=date_trunc('month', s.obs_date::timestamp)::date"""
        # A changed value for a stored key is reported, never overwritten.
        for r in conn.execute(f"""SELECT s.line, s.raw FROM stage s JOIN price_observation o ON {match}
                WHERE (o.obs_date,o.priceflag,o.price,o.usdprice)
                      IS DISTINCT FROM (s.obs_date,s.priceflag,s.price,s.usdprice)""").fetchall():
            rejects.append((price_path, r["line"], "conflicts with the stored observation", r["raw"]))
        present = conn.execute(f"""SELECT count(*) AS n FROM stage s JOIN price_observation o ON {match}
                WHERE (o.obs_date,o.priceflag,o.price,o.usdprice)
                      IS NOT DISTINCT FROM (s.obs_date,s.priceflag,s.price,s.usdprice)""").fetchone()["n"]
        loaded = conn.execute("""INSERT INTO price_observation
                (market_id,commodity_id,obs_date,unit,pricetype,currency,priceflag,price,usdprice,import_id)
                SELECT market_id,commodity_id,obs_date,unit,pricetype,currency,priceflag,price,usdprice,%s
                FROM stage ORDER BY line
                ON CONFLICT ON CONSTRAINT one_price_per_series_month DO NOTHING""", (iid,)).rowcount
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO import_rejection VALUES (%s,%s,%s,%s,%s)",
                [(iid, str(f), line, why, json.dumps(raw)) for f, line, why, raw in rejects])
        conn.execute("UPDATE import_run SET loaded=%s, already_present=%s, rejected=%s WHERE import_id=%s",
                     (loaded, present, len(rejects), iid))
        conn.execute("SELECT refresh_summaries()")
    return {"import_id": iid, "loaded": loaded, "already_present": present,
            "rejected": len(rejects), "reasons": dict(Counter(x[2] for x in rejects))}

if __name__ == "__main__":
    args = sys.argv[1:] or ["data/wfp_food_prices_eth.csv", "data/wfp_markets_eth.csv"]
    with db.connect(autocommit=True) as c:
        print(run_import(c, *args))
