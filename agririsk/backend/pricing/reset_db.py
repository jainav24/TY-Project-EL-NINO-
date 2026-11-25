"""Database Reset CLI Utility for AgriRisk AI.

Usage:
    python -m backend.pricing.reset_db

Drops all existing SQLite tables and recreates them according to docs/pricing_design.md.
"""

from __future__ import annotations

from backend.pricing.db import reset_db


def main() -> None:
    print("Resetting AgriRisk AI SQLite database schema...")
    reset_db()
    print("Database schema successfully recreated.")


if __name__ == "__main__":
    main()
