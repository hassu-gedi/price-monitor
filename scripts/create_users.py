"""Create login users. Passwords come from environment variables, never from the repository."""
import os
from psycopg import sql
from app import db

with db.connect(autocommit=True) as c:
    for user, role in [("analyst_user","pm_analyst"), ("reviewer_user","pm_reviewer"),
                       ("reviewer2_user","pm_reviewer"), ("importer_user","pm_importer")]:
        pw = os.environ["PM_PASSWORD"]
        exists = c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (user,)).fetchone()
        c.execute(sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(
            sql.SQL("ALTER" if exists else "CREATE"), sql.Identifier(user), sql.Literal(pw)))
        c.execute(sql.SQL("GRANT {} TO {}").format(sql.Identifier(role), sql.Identifier(user)))
        print(user, "->", role)
