"""Verify and benchmark NFR-06: database rebuildable from scratch in under 30 seconds.

Usage:
    python -m scripts.verify_rebuild
    python -m scripts.verify_rebuild --runs 5 --report docs/rebuild/nfr-06.md
"""
import argparse
import contextlib
import io
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from app import create_app
from app.db import connect
from scripts.init_db import TABLE_ORDER, create_tables, drop_all, seed_tables

THRESHOLD_SECONDS = 30.0
EXPECTED_TABLES = [table for table, _ in TABLE_ORDER]


def _table_counts(conn):
    cur = conn.cursor()
    counts = {}
    for table in EXPECTED_TABLES:
        cur.execute(f"SELECT COUNT(*) FROM `{table}`")
        counts[table] = cur.fetchone()[0]
    cur.close()
    return counts


def _schema_stats(conn):
    cur = conn.cursor()
    cur.execute("SELECT VERSION()")
    mysql_version = cur.fetchone()[0]
    cur.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'
        """
    )
    table_count = cur.fetchone()[0]
    cur.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.TABLE_CONSTRAINTS
        WHERE TABLE_SCHEMA = DATABASE() AND CONSTRAINT_TYPE = 'FOREIGN KEY'
        """
    )
    fk_count = cur.fetchone()[0]
    cur.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.TABLE_CONSTRAINTS
        WHERE TABLE_SCHEMA = DATABASE() AND CONSTRAINT_TYPE = 'CHECK'
        """
    )
    check_count = cur.fetchone()[0]
    cur.close()
    return {
        "mysql_version": mysql_version,
        "table_count": table_count,
        "fk_count": fk_count,
        "check_count": check_count,
    }


def _single_rebuild(scale, quiet=True):
    conn = connect()
    buf = io.StringIO()
    cm = contextlib.redirect_stdout(buf) if quiet else contextlib.nullcontext()
    try:
        with cm:
            t0 = time.perf_counter()
            drop_all(conn)
            t1 = time.perf_counter()
            create_tables(conn)
            t2 = time.perf_counter()
            seed_tables(conn, scale)
            t3 = time.perf_counter()
        counts = _table_counts(conn)
        stats = _schema_stats(conn)
    finally:
        conn.close()

    return {
        "drop_s": t1 - t0,
        "create_s": t2 - t1,
        "seed_s": t3 - t2,
        "total_s": t3 - t0,
        "counts": counts,
        "stats": stats,
    }


def _benchmark_scale(scale, runs):
    results = []
    for i in range(1, runs + 1):
        res = _single_rebuild(scale, quiet=True)
        results.append(res)
        print(
            f"  [scale {scale}x | run {i}/{runs}] "
            f"drop={res['drop_s']:.3f}s, create={res['create_s']:.3f}s, "
            f"seed={res['seed_s']:.3f}s, total={res['total_s']:.3f}s"
        )

    totals = [r["total_s"] for r in results]
    drops = [r["drop_s"] for r in results]
    creates = [r["create_s"] for r in results]
    seeds = [r["seed_s"] for r in results]

    baseline_counts = results[0]["counts"]
    deterministic = all(r["counts"] == baseline_counts for r in results)

    return {
        "scale": scale,
        "runs": runs,
        "results": results,
        "min_s": min(totals),
        "median_s": statistics.median(totals),
        "max_s": max(totals),
        "mean_drop_s": statistics.mean(drops),
        "mean_create_s": statistics.mean(creates),
        "mean_seed_s": statistics.mean(seeds),
        "counts": baseline_counts,
        "total_rows": sum(baseline_counts.values()),
        "stats": results[-1]["stats"],
        "deterministic": deterministic,
        "passed": max(totals) < THRESHOLD_SECONDS and deterministic,
    }


def _verify_health_endpoint(expected_counts):
    app = create_app()
    with app.test_client() as client:
        resp = client.get("/health")
        if resp.status_code != 200:
            return False, f"HTTP {resp.status_code}"
        data = resp.get_json() or {}

        counts_map = None
        table_names = None
        raw_tables = data.get("tables") if isinstance(data, dict) else data

        if isinstance(raw_tables, dict):
            counts_map = raw_tables
        elif isinstance(raw_tables, list):
            if raw_tables and isinstance(raw_tables[0], dict):
                counts_map = {}
                for item in raw_tables:
                    name = item.get("table") or item.get("name") or item.get("TABLE_NAME")
                    cnt = item.get("rows")
                    if cnt is None:
                        cnt = item.get("count")
                    if cnt is None:
                        cnt = item.get("row_count")
                    if name is not None and cnt is not None:
                        counts_map[name] = cnt
            else:
                table_names = set(raw_tables)
        elif isinstance(data, dict) and any(t in data for t in expected_counts):
            counts_map = data

        if counts_map is not None:
            mismatches = [
                f"{t}: expected {c}, got {counts_map.get(t)}"
                for t, c in expected_counts.items()
                if counts_map.get(t) != c
            ]
            if mismatches:
                return False, "; ".join(mismatches)
            return True, f"HTTP 200 OK (all {len(expected_counts)} table row counts match)"

        if table_names is not None:
            missing = [t for t in expected_counts if t not in table_names]
            if missing:
                return False, f"Missing tables in /health: {', '.join(missing)}"
            return True, f"HTTP 200 OK (all {len(expected_counts)} tables reported)"

        return True, "HTTP 200 OK"


def _render_report(summary_1x, summary_10x, health_ok, health_msg):
    stats = summary_1x["stats"]
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    overall_pass = (
        summary_1x["passed"]
        and summary_10x["passed"]
        and stats["table_count"] == len(EXPECTED_TABLES)
        and health_ok
    )

    lines = [
        "# NFR-06: Database Rebuild From Scratch (< 30 Seconds)",
        "",
        "**Requirement (NFR-06):** The database must be rebuildable from scratch (dropping all tables, recreating the schema in foreign-key order, and loading deterministic seed data) in under **30 seconds**.",
        "",
        f"**Status:** {'PASS' if overall_pass else 'FAIL'}  ",
        f"**Measured at:** {timestamp}  ",
        f"**Environment:** MySQL `{stats['mysql_version']}` (Docker `hwm-mysql`), Python `{platform.python_version()}`, `{platform.platform()}`",
        "",
        "## How to reproduce",
        "",
        "```bash",
        "# Rebuild and seed (1x)",
        "python -m scripts.init_db --seed",
        "",
        "# Rebuild and seed (10x)",
        "python -m scripts.init_db --seed --scale 10",
        "",
        "# Run the full NFR-06 verification and regenerate this report",
        "python -m scripts.verify_rebuild --runs 5 --report docs/rebuild/nfr-06.md",
        "```",
        "",
        "To also reset the MySQL Docker volume completely from zero:",
        "",
        "```bash",
        "docker compose down -v && docker compose up -d",
        "python -m scripts.init_db --seed",
        "```",
        "",
        "## Timing Summary",
        "",
        "| Dataset | Runs | Total Rows | Avg Drop (s) | Avg Schema (s) | Avg Seed (s) | Min Total (s) | Median Total (s) | Max Total (s) | Target | Result |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]

    for s in (summary_1x, summary_10x):
        lines.append(
            f"| {s['scale']}x seed | {s['runs']} | {s['total_rows']:,} | "
            f"{s['mean_drop_s']:.3f} | {s['mean_create_s']:.3f} | {s['mean_seed_s']:.3f} | "
            f"{s['min_s']:.3f} | {s['median_s']:.3f} | {s['max_s']:.3f} | "
            f"< {THRESHOLD_SECONDS:.0f} s | {'PASS' if s['passed'] else 'FAIL'} |"
        )

    lines += [
        "",
        "## Schema & Integrity Verification",
        "",
        f"- **Base tables created:** `{stats['table_count']} / {len(EXPECTED_TABLES)}` (all tables in `TABLE_ORDER`)",
        f"- **Foreign key constraints:** `{stats['fk_count']}`",
        f"- **Check constraints:** `{stats['check_count']}`",
        f"- **Deterministic 1x rebuilds:** `{'PASS' if summary_1x['deterministic'] else 'FAIL'}` (identical row counts across all {summary_1x['runs']} runs)",
        f"- **Deterministic 10x rebuilds:** `{'PASS' if summary_10x['deterministic'] else 'FAIL'}` (identical row counts across all {summary_10x['runs']} runs)",
        f"- **Flask `/health` check after 1x rebuild:** `{'PASS' if health_ok else 'FAIL'}` — {health_msg}",
        "",
        "## Seeded Row Counts per Table",
        "",
        "| Table | 1x Rows | 10x Rows |",
        "|---|---:|---:|",
    ]

    for table in EXPECTED_TABLES:
        lines.append(f"| `{table}` | {summary_1x['counts'][table]:,} | {summary_10x['counts'][table]:,} |")

    lines.append(
        f"| **Total** | **{summary_1x['total_rows']:,}** | **{summary_10x['total_rows']:,}** |"
    )
    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=5, help="number of timed rebuilds per scale (default 5)")
    parser.add_argument("--report", type=Path, help="optional path to write the Markdown report")
    args = parser.parse_args()

    print(f"Running NFR-06 rebuild verification ({args.runs} runs per scale, limit < {THRESHOLD_SECONDS:.0f}s)...")
    print("\n1) 10x dataset rebuilds:")
    summary_10x = _benchmark_scale(10, args.runs)

    print("\n2) 1x dataset rebuilds (left active in database after verification):")
    summary_1x = _benchmark_scale(1, args.runs)

    health_ok, health_msg = _verify_health_endpoint(summary_1x["counts"])
    print(f"\nFlask /health check: {'PASS' if health_ok else 'FAIL'} ({health_msg})")

    report_md = _render_report(summary_1x, summary_10x, health_ok, health_msg)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report_md, encoding="utf-8")
        print(f"Wrote report to {args.report}")

    ok = (
        summary_1x["passed"]
        and summary_10x["passed"]
        and summary_1x["stats"]["table_count"] == len(EXPECTED_TABLES)
        and health_ok
    )
    print(f"\nOverall NFR-06 result: {'PASS' if ok else 'FAIL'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
