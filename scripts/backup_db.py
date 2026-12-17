"""Keep the separate backup database an exact copy of the primary (NFR-07).

    python -m scripts.backup_db                    # copy primary -> backup, then verify
    python -m scripts.backup_db --verify           # only compare primary and backup
    python -m scripts.backup_db --report FILE.md   # also write the results as Markdown
    python -m scripts.backup_db --restore --yes    # copy backup -> primary (after a failure)

The backup is the db_backup service in docker-compose.yml: its own MySQL server, container
and volume, so it survives losing the primary. Connection settings come from .env through
app.config.database_settings(). To switch the application to the backup, set
DB_TARGET=backup in .env and restart Flask; set it back to primary afterwards.

How a copy works:
1. The source is read inside START TRANSACTION WITH CONSISTENT SNAPSHOT, so every table is
   copied as it was at one moment, even while the app keeps writing.
2. All tables of the target are dropped, then recreated with the source's own
   SHOW CREATE TABLE statements (columns, keys, CHECK constraints, AUTO_INCREMENT).
3. Rows are copied table by table in foreign-key order, BATCH_SIZE rows per INSERT.
4. Every table is verified: same row count and same CHECKSUM TABLE value on both sides.
   The schema is verified too: columns, CHECK constraints, keys, foreign key rules and
   table options, read from information_schema. The script exits with status 1 if
   anything differs.

Only raw SQL through mysql-connector is used (no ORM, no mysqldump).
"""
import argparse
import sys
import time
from datetime import datetime

import mysql.connector

from app.config import database_settings
from scripts.init_db import TABLE_ORDER

BATCH_SIZE = 1000

LIST_TABLES_SQL = """
    SELECT TABLE_NAME
    FROM information_schema.TABLES
    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'
"""


def connect(target):
    s = database_settings(target)
    return mysql.connector.connect(host=s["host"], port=s["port"], user=s["user"],
                                   password=s["password"], database=s["database"],
                                   autocommit=False)


def describe(target):
    s = database_settings(target)
    return f"{target} ({s['host']}:{s['port']}/{s['database']})"


def table_names(conn):
    cur = conn.cursor()
    cur.execute(LIST_TABLES_SQL)
    names = [row[0] for row in cur.fetchall()]
    cur.close()
    return names


def in_fk_order(names):
    """Tables in TABLE_ORDER first (parents before children), then any others by name."""
    known = [t for t, _ in TABLE_ORDER if t in names]
    return known + sorted(set(names) - set(known))


# Table names below always come from information_schema of our own database, never from
# user input, so they are put into the SQL with backticks (they cannot be %s parameters).

def copy_database(src, dst, log=print):
    """Copy every table of src into dst. Returns {table: rows copied}."""
    src_cur = src.cursor()
    src_cur.execute("SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ")
    src_cur.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
    tables = in_fk_order(table_names(src))

    dst_cur = dst.cursor()
    dst_cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    for name in table_names(dst):
        dst_cur.execute(f"DROP TABLE IF EXISTS `{name}`")

    copied = {}
    for name in tables:
        src_cur.execute(f"SHOW CREATE TABLE `{name}`")
        dst_cur.execute(src_cur.fetchall()[0][1])

        src_cur.execute(f"SELECT * FROM `{name}`")
        columns = ", ".join(f"`{d[0]}`" for d in src_cur.description)
        placeholders = ", ".join(["%s"] * len(src_cur.description))
        insert = f"INSERT INTO `{name}` ({columns}) VALUES ({placeholders})"
        count = 0
        while True:
            rows = src_cur.fetchmany(BATCH_SIZE)
            if not rows:
                break
            dst_cur.executemany(insert, rows)
            count += len(rows)
        dst.commit()
        copied[name] = count
        log(f"  copied {name}: {count} rows")

    dst_cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    dst.commit()
    src.commit()  # ends the read-only snapshot
    src_cur.close()
    dst_cur.close()
    return copied


def table_stats(conn, names):
    """{table: (row count, CHECKSUM TABLE value)} for the given tables that exist."""
    existing = set(table_names(conn))
    cur = conn.cursor()
    stats = {}
    for name in names:
        if name not in existing:
            stats[name] = None
            continue
        cur.execute(f"SELECT COUNT(*) FROM `{name}`")
        count = cur.fetchall()[0][0]
        cur.execute(f"CHECKSUM TABLE `{name}`")
        checksum = cur.fetchall()[0][1]
        stats[name] = (count, checksum)
    cur.close()
    conn.commit()
    return stats


def compare(src, dst):
    """One result row per table: (table, source stats, target stats, equal?)."""
    names = in_fk_order(sorted(set(table_names(src)) | set(table_names(dst))))
    a, b = table_stats(src, names), table_stats(dst, names)
    return [(name, a[name], b[name], a[name] is not None and a[name] == b[name]) for name in names]


# The schema, read from information_schema, so that it is compared by meaning. (The text of
# SHOW CREATE TABLE can differ between servers even for the same table, for example whether
# it repeats "CHARACTER SET utf8mb4" next to each column.)
SCHEMA_SQL = {
    "columns": """
        SELECT TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT,
               CHARACTER_SET_NAME, COLLATION_NAME, EXTRA, COLUMN_KEY
        FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() ORDER BY 1, 2""",
    "check constraints": """
        SELECT tc.TABLE_NAME, cc.CONSTRAINT_NAME, cc.CHECK_CLAUSE
        FROM information_schema.CHECK_CONSTRAINTS cc
        JOIN information_schema.TABLE_CONSTRAINTS tc
          ON tc.CONSTRAINT_SCHEMA = cc.CONSTRAINT_SCHEMA AND tc.CONSTRAINT_NAME = cc.CONSTRAINT_NAME
        WHERE cc.CONSTRAINT_SCHEMA = DATABASE() ORDER BY 1, 2""",
    "keys": """
        SELECT TABLE_NAME, CONSTRAINT_NAME, COLUMN_NAME, ORDINAL_POSITION,
               REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
        FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = DATABASE() ORDER BY 1, 2, 4""",
    "foreign key rules": """
        SELECT TABLE_NAME, CONSTRAINT_NAME, UPDATE_RULE, DELETE_RULE
        FROM information_schema.REFERENTIAL_CONSTRAINTS WHERE CONSTRAINT_SCHEMA = DATABASE() ORDER BY 1, 2""",
    "tables": """
        SELECT TABLE_NAME, ENGINE, TABLE_COLLATION, AUTO_INCREMENT
        FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() ORDER BY 1""",
}


def schema_info(conn):
    cur = conn.cursor()
    info = {}
    for part, sql in SCHEMA_SQL.items():
        cur.execute(sql)
        info[part] = cur.fetchall()
    cur.close()
    conn.commit()
    return info


def compare_schema(src, dst):
    """One result row per schema part: (part, number of rows in source, equal?)."""
    a, b = schema_info(src), schema_info(dst)
    return [(part, len(a[part]), a[part] == b[part]) for part in SCHEMA_SQL]


def format_report(results, source, target, seconds, copied, schema=()):
    lines = [
        "# NFR-07 backup run",
        "",
        f"Date: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Source: {source}",
        f"Target: {target}",
        f"Copy time: {seconds:.2f} s" if copied else "Mode: verify only (no copy)",
        "",
        "| Table | Source rows | Backup rows | Source checksum | Backup checksum | Match |",
        "| --- | ---: | ---: | ---: | ---: | :---: |",
    ]
    for name, s, t, ok in results:
        cells = [str(v) if v is not None else "missing" for v in
                 ((s or (None, None))[0], (t or (None, None))[0], (s or (None, None))[1], (t or (None, None))[1])]
        lines.append(f"| {name} | {' | '.join(cells)} | {'yes' if ok else '**NO**'} |")
    total = sum(s[0] for _, s, _, _ in results if s)
    lines += ["", f"Tables: {len(results)}, rows in source: {total}, "
                  f"all equal: {'yes' if all(ok for *_, ok in results) else 'NO'}"]
    if schema:
        lines += ["", "| Schema (information_schema) | Entries in source | Match |", "| --- | ---: | :---: |"]
        lines += [f"| {part} | {n} | {'yes' if ok else '**NO**'} |" for part, n, ok in schema]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="only compare primary and backup")
    mode.add_argument("--restore", action="store_true", help="copy backup -> primary instead")
    parser.add_argument("--yes", action="store_true", help="confirm --restore (it replaces the primary)")
    parser.add_argument("--report", metavar="FILE", help="write the result table as Markdown to FILE")
    args = parser.parse_args(argv)

    source, target = ("backup", "primary") if args.restore else ("primary", "backup")
    if args.restore and not args.yes:
        parser.error("--restore replaces every table of the primary database; add --yes to confirm")

    src, dst = connect(source), connect(target)
    try:
        copied, seconds = {}, 0.0
        if not args.verify:
            print(f"Copying {describe(source)} -> {describe(target)}")
            start = time.perf_counter()
            copied = copy_database(src, dst)
            seconds = time.perf_counter() - start
            print(f"Copied {len(copied)} tables, {sum(copied.values())} rows in {seconds:.2f} s.")
        print(f"Verifying {describe(source)} against {describe(target)}")
        results = compare(src, dst)
        schema = compare_schema(src, dst)
    finally:
        src.close()
        dst.close()

    for name, s, t, ok in results:
        print(f"  {'ok ' if ok else 'DIFF'} {name}: {s[0] if s else 'missing'} / {t[0] if t else 'missing'} rows")
    for part, n, ok in schema:
        print(f"  {'ok ' if ok else 'DIFF'} schema {part}: {n} entries")
    report = format_report(results, describe(source), describe(target), seconds, copied, schema)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"Report written to {args.report}")

    if all(ok for *_, ok in results) and all(ok for *_, ok in schema):
        print("Backup and primary are identical." if not args.restore else "Primary restored from the backup.")
        return 0
    print("Some tables differ; see above.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
