"""Database migration routines for AgriRisk AI.

Ensures schema evolution (e.g. user_id, public_policy_id) is applied seamlessly
to existing SQLite databases, backfilling generated public identifiers where missing.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Engine

from backend.auth.security import generate_public_policy_id


def run_migrations(engine: Engine) -> None:
    """Run incremental migrations on SQLite database."""
    with engine.connect() as conn:
        # Check if users table exists and inspect columns
        check_users = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='users'")
        ).fetchone()
        if check_users:
            u_cols_info = conn.execute(text("PRAGMA table_info(users)")).fetchall()
            u_col_names = {row[1] for row in u_cols_info}
            if "age" not in u_col_names:
                conn.execute(text("ALTER TABLE users ADD COLUMN age INTEGER"))
            if "gender" not in u_col_names:
                conn.execute(text("ALTER TABLE users ADD COLUMN gender VARCHAR(32)"))
            if "mobile" not in u_col_names:
                conn.execute(text("ALTER TABLE users ADD COLUMN mobile VARCHAR(16)"))
            if "preferred_language" not in u_col_names:
                conn.execute(text("ALTER TABLE users ADD COLUMN preferred_language VARCHAR(16) DEFAULT 'en'"))
            if "land_reference" not in u_col_names:
                conn.execute(text("ALTER TABLE users ADD COLUMN land_reference VARCHAR(64)"))

        # Check if policies table exists
        check_table = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='policies'")
        ).fetchone()
        if not check_table:
            return

        # Inspect columns of policies table
        cols_info = conn.execute(text("PRAGMA table_info(policies)")).fetchall()
        col_names = {row[1] for row in cols_info}

        # 1. Add user_id column if missing
        if "user_id" not in col_names:
            conn.execute(
                text("ALTER TABLE policies ADD COLUMN user_id VARCHAR(36) REFERENCES users(id)")
            )
            conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_policies_user_id ON policies (user_id)")
            )

        # 2. Add public_policy_id column if missing
        if "public_policy_id" not in col_names:
            conn.execute(
                text("ALTER TABLE policies ADD COLUMN public_policy_id VARCHAR(32)")
            )

        # 3. Backfill public_policy_id for any existing policies where it is NULL
        rows = conn.execute(
            text("SELECT policy_id, year FROM policies WHERE public_policy_id IS NULL")
        ).fetchall()

        used_ids = set()
        existing = conn.execute(
            text("SELECT public_policy_id FROM policies WHERE public_policy_id IS NOT NULL")
        ).fetchall()
        for r in existing:
            if r[0]:
                used_ids.add(r[0])

        for policy_id, yr in rows:
            year_val = yr if (yr and 2000 <= yr <= 2100) else 2026
            candidate = generate_public_policy_id(year_val)
            while candidate in used_ids:
                candidate = generate_public_policy_id(year_val)
            used_ids.add(candidate)
            conn.execute(
                text("UPDATE policies SET public_policy_id = :pid WHERE policy_id = :orig_id"),
                {"pid": candidate, "orig_id": policy_id},
            )

        # 4. Create unique index on public_policy_id
        conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_policies_public_policy_id "
                "ON policies (public_policy_id)"
            )
        )
        conn.commit()
