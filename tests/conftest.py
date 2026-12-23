"""Tests build a throwaway database (pm_test) from empty. Run as a PostgreSQL superuser."""
from pathlib import Path
import pytest
from app import db
from app.importer import run_import

ROOT = Path(__file__).parent.parent
PRICES, MARKETS = ROOT/"data/wfp_food_prices_eth.csv", ROOT/"data/wfp_markets_eth.csv"

@pytest.fixture(scope="session")
def dsn():
    with db.connect("dbname=postgres", autocommit=True) as c:
        c.execute("DROP DATABASE IF EXISTS pm_test WITH (FORCE)")
        c.execute("CREATE DATABASE pm_test")
    with db.connect("dbname=pm_test", autocommit=True) as c:
        for f in ("sql/01_schema.sql", "sql/02_roles.sql"):
            c.execute((ROOT/f).read_text())
        run_import(c, PRICES, MARKETS)
    return "dbname=pm_test"

@pytest.fixture
def conn(dsn):
    with db.connect(dsn, autocommit=True) as c:
        yield c
