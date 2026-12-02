"""Rebuild the database from a clean state.

    python -m scripts.init_db                # drop all tables, create them from schema/
    python -m scripts.init_db --seed         # ... and fill them with sample data (1x)
    python -m scripts.init_db --seed --scale 10   # 10x data volume (NFR-05)

Tables are created in TABLE_ORDER so that every foreign key points to a table
that already exists. A table whose schema/<Table>.sql or seed/<module>.py file
does not exist yet is skipped with a warning, so the script works while the
team is still adding tables.
"""
import argparse
import importlib
import random
import time
from pathlib import Path

from faker import Faker

from app.db import connect

ROOT = Path(__file__).resolve().parent.parent

# (table name, seed module name) in foreign-key dependency order.
TABLE_ORDER = [
    ("Admin", "admin"),
    ("Student", "student"),
    ("Instructor", "instructor"),
    ("Category", "category"),
    ("Workshop", "workshop"),
    ("WorkshopSession", "workshop_session"),
    ("EnrollsIn", "enrolls_in"),
    ("Reviews", "reviews"),
    ("Wishlists", "wishlists"),
    ("UserBan", "user_ban"),
    ("WorkshopBan", "workshop_ban"),
]

RANDOM_SEED = 302


def split_statements(sql):
    """Split a .sql file into statements (no stored procedures, so ';' is enough)."""
    lines = [ln for ln in sql.splitlines() if not ln.strip().startswith("--")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def drop_all(conn):
    cur = conn.cursor()
    cur.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()")
    tables = [r[0] for r in cur.fetchall()]
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    for t in tables:
        cur.execute(f"DROP TABLE IF EXISTS `{t}`")
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    conn.commit()
    cur.close()
    print(f"Dropped {len(tables)} table(s).")


def create_tables(conn):
    cur = conn.cursor()
    for table, _ in TABLE_ORDER:
        path = ROOT / "schema" / f"{table}.sql"
        if not path.exists():
            print(f"  [skip] schema/{table}.sql not found")
            continue
        for stmt in split_statements(path.read_text(encoding="utf-8")):
            cur.execute(stmt)
        print(f"  created {table}")
    conn.commit()
    cur.close()


def seed_tables(conn, scale):
    Faker.seed(RANDOM_SEED)
    fake = Faker("en_US")
    rng = random.Random(RANDOM_SEED)
    for table, module in TABLE_ORDER:
        if not (ROOT / "seed" / f"{module}.py").exists():
            print(f"  [skip] seed/{module}.py not found")
            continue
        mod = importlib.import_module(f"seed.{module}")
        mod.seed(conn, fake, rng, scale)
        conn.commit()
        cur = conn.cursor()
        cur.execute(f"SELECT COUNT(*) FROM `{table}`")
        print(f"  seeded {table}: {cur.fetchone()[0]} rows")
        cur.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", action="store_true", help="insert sample data after creating the tables")
    parser.add_argument("--scale", type=int, default=1, help="data volume multiplier (default 1)")
    args = parser.parse_args()

    start = time.perf_counter()
    conn = connect()
    try:
        drop_all(conn)
        print("Creating tables:")
        create_tables(conn)
        if args.seed:
            print(f"Seeding data (scale {args.scale}):")
            seed_tables(conn, args.scale)
    finally:
        conn.close()
    print(f"Done in {time.perf_counter() - start:.1f} s.")


if __name__ == "__main__":
    main()
