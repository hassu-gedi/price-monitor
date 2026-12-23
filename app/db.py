import os
from pathlib import Path
import psycopg
from psycopg.rows import dict_row

def connect(dsn=None, **kw):
    """Connection settings come from DATABASE_URL or the standard PG* variables."""
    return psycopg.connect(dsn or os.environ.get("DATABASE_URL", ""), row_factory=dict_row, **kw)

def load_queries():
    text = (Path(__file__).parent / "reports.sql").read_text(encoding="utf-8")
    out = {}
    for block in text.split("-- name: ")[1:]:
        name, sql = block.split("\n", 1)
        out[name.strip()] = sql.strip().rstrip(";")
    return out

QUERIES = load_queries()

def run(conn, name, params):
    return conn.execute(QUERIES[name], params).fetchall()
