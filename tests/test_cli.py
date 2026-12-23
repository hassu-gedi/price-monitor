"""Tests for the command line application (app/cli.py)."""
import pytest
from app.cli import main

@pytest.fixture(autouse=True)
def use_test_database(dsn, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("PGDATABASE", "pm_test")

def test_rule_command_prints_the_result(capsys):
    main(["rule"])
    out = capsys.readouterr().out
    assert "flags included: actual" in out
    assert "2025-04" in out and "Yabelo" in out

def test_start_after_end_is_refused():
    with pytest.raises(SystemExit, match="start month is after end month"):
        main(["rule", "--start", "2025-06", "--end", "2025-01"])
