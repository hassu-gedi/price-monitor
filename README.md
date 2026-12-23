# Ethiopian Market Price Monitor (CS2030, Section A, Group 4)
Vegetable oil (1 L), Yabelo (479) and Wolenchiti (468), retail ETB, 2025, flag `actual`.

## Requirements
PostgreSQL 16 (tested), Python 3.10+, `pip install -r requirements.txt`

## Run from an empty database
Connection settings use the standard PostgreSQL variables. Start as a superuser.

Windows PowerShell:

    $env:PGUSER="postgres"; $env:PGPASSWORD="<your password>"; $env:PGHOST="localhost"
    createdb price_monitor
    $env:PGDATABASE="price_monitor"
    psql -v ON_ERROR_STOP=1 -f sql/01_schema.sql -f sql/02_roles.sql
    $env:PM_PASSWORD="<password for the demo logins>"
    python -m scripts.create_users
    python -m app.importer

Linux/macOS: use `export NAME=value` instead of `$env:NAME="value"`.
If `psql` or `createdb` is not found, add PostgreSQL's `bin` folder to PATH.

## Application
    python -m app.cli history --market 479
    python -m app.cli compare            # includes the group rule
    python -m app.cli rule
    python -m app.cli changes
    python -m app.cli coverage --area Oromia
    python -m app.cli file OBS_ID "reason" --priority high
    python -m app.cli queue
    python -m app.cli resolve CASE_ID "Keep" "reason"
    python -m app.cli status

To act as a role, set `PGUSER` to `analyst_user`, `reviewer_user` or `importer_user`
and `PGPASSWORD` to the demo password.

## Verification (as superuser)
    pytest -v                            # builds and uses a separate database, pm_test
    python -m scripts.explain            # plan before and after the index
    python -m scripts.backup_restore     # pg_dump, pg_restore, comparison

Output from our runs is in `evidence/`.

## Member contributions
| Member | Database contribution | Test |
|---|---|---|
| Hasset Gedion Ayalew | schema, constraints and import: `sql/01_schema.sql, app/importer.py` | `tests/test_import.py` |
| Muktar Mama Ibrahim | reports and group rule: `app/reports.sql` | `tests/test_reports.py` |
| Oliyad Shiferaw Zewdie | review workflow, triggers and locking: `app/cases.py, triggers in sql/01_schema.sql` | `tests/test_workflow.py` |
| Tsion Mulat Beyene | roles, query plan and restore: `sql/02_roles.sql, scripts/` | `tests/test_access.py` |
| Mustefa Nuguse Bone | command line application: `app/cli.py` | `tests/test_cli.py` |

## Data credit
World Food Programme Price Database via HDX, CC BY 3.0 IGO. See `data/Data_Source.txt`.
Course CSV files are unmodified.
