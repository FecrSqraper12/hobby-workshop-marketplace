"""Benchmark catalog and enrollment-history queries on disposable MySQL 8 datasets."""

import argparse
import html
import http.client
import math
import os
from pathlib import Path
import platform
import re
import secrets
import statistics
import subprocess
import threading
import time

import mysql.connector
from werkzeug.serving import WSGIRequestHandler, make_server

from app import create_app
from app.auth_utils import make_jwt
from app.config import Config
from app.routes.main import CATALOG_SQL
from app.routes.student import HISTORY_SQL
from scripts.init_db import TABLE_ORDER, create_tables, seed_tables


class QuietHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        pass


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=60).strip()


def stats(samples):
    ordered = sorted(samples)
    return [min(ordered), max(ordered), statistics.mean(ordered), statistics.median(ordered),
            ordered[math.ceil(len(ordered) * .95) - 1], ordered[math.ceil(len(ordered) * .99) - 1],
            sum(value >= 1000 for value in samples)]


def measure(action):
    for _ in range(10):
        action()
    samples = []
    for _ in range(200):
        start = time.perf_counter()
        action()
        samples.append((time.perf_counter() - start) * 1000)
    return stats(samples)


def run_scale(port, password, scale):
    database = f"nfr05_{scale}x"
    root = mysql.connector.connect(host="127.0.0.1", port=port, user="root", password=password)
    with root.cursor() as cursor:
        cursor.execute(f"CREATE DATABASE {database} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    root.close()

    class BenchmarkConfig(Config):
        MYSQL_HOST = "127.0.0.1"
        MYSQL_PORT = port
        MYSQL_USER = "root"
        MYSQL_PASSWORD = password
        MYSQL_DATABASE = database
        SECRET_KEY = secrets.token_hex(32)
        TESTING = True

    conn = mysql.connector.connect(host="127.0.0.1", port=port, user="root",
                                   password=password, database=database)
    create_tables(conn)
    seed_tables(conn, scale)
    cur = conn.cursor(dictionary=True, buffered=True)
    counts = {}
    for table, _ in TABLE_ORDER:
        cur.execute(f"SELECT COUNT(*) AS n FROM `{table}`")
        counts[table] = cur.fetchone()["n"]
    checks = {
        "capacity": """SELECT COUNT(*) AS n FROM WorkshopSession s
            WHERE (SELECT COUNT(*) FROM EnrollsIn e WHERE e.session_id=s.session_id
                   AND e.status='ACTIVE') > s.capacity""",
        "enrollment consistency": """SELECT COUNT(*) AS n FROM EnrollsIn
            WHERE amount_paid < 0 OR (status='DROPPED') <> (dropped_at IS NOT NULL)""",
        "session dates": "SELECT COUNT(*) AS n FROM WorkshopSession WHERE end_date < start_date OR capacity <= 0",
        "orphan enrollment": """SELECT COUNT(*) AS n FROM EnrollsIn e
            LEFT JOIN Student st ON st.student_id=e.student_id
            LEFT JOIN WorkshopSession s ON s.session_id=e.session_id
            WHERE st.student_id IS NULL OR s.session_id IS NULL""",
    }
    for label, statement in checks.items():
        cur.execute(statement)
        if cur.fetchone()["n"]:
            raise RuntimeError(f"{scale}x dataset failed {label} integrity check")
    cur.execute("""SELECT s.student_id, s.full_name, COUNT(e.session_id) AS n
        FROM Student s LEFT JOIN EnrollsIn e ON e.student_id=s.student_id
        WHERE s.is_verified = TRUE AND NOT EXISTS
          (SELECT 1 FROM UserBan b WHERE b.student_id=s.student_id AND b.lifted_at IS NULL)
        GROUP BY s.student_id, s.full_name ORDER BY n, s.student_id""")
    students = cur.fetchall()
    populated = [student for student in students if student["n"]]
    empty = next(student for student in students if student["n"] == 0)
    typical, heavy = populated[len(populated) // 2], populated[-1]
    cur.execute("SELECT category_id FROM Category ORDER BY category_id LIMIT 1")
    category = cur.fetchone()["category_id"]
    scenarios = [
        ("All catalog", CATALOG_SQL, (None, None), "/catalog", None),
        ("Filtered catalog", CATALOG_SQL, (category, category), f"/catalog?category_id={category}", None),
        ("Typical history", HISTORY_SQL, (typical["student_id"],), "/enrollments", typical),
        ("Heavy history", HISTORY_SQL, (heavy["student_id"],), "/enrollments", heavy),
        ("Empty history", HISTORY_SQL, (empty["student_id"],), "/enrollments", empty),
    ]
    app = create_app(BenchmarkConfig)
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=QuietHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    results = []
    plans = []
    try:
        guest = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=30)
        guest.request("GET", "/enrollments")
        response = guest.getresponse()
        response.read()
        if response.status != 302 or "/login" not in response.getheader("Location", ""):
            raise RuntimeError("Guest access to enrollment history was not redirected")
        guest.close()
        for name, sql, params, path, student in scenarios:
            def sql_call():
                cur.execute(sql, params)
                return cur.fetchall()

            expected = sql_call()
            if not student:
                cur.execute("""SELECT w.workshop_id FROM Workshop w
                    WHERE w.approval_status='APPROVED' AND w.is_published=TRUE
                    AND NOT EXISTS (SELECT 1 FROM WorkshopBan b
                                    WHERE b.workshop_id=w.workshop_id AND b.lifted_at IS NULL)
                    AND (%s IS NULL OR w.category_id=%s)""", params)
                visible_ids = {row["workshop_id"] for row in cur.fetchall()}
                if {row["workshop_id"] for row in expected} != visible_ids:
                    raise RuntimeError(f"{name}: catalog visibility mismatch")
            token = None
            if student:
                with app.app_context():
                    token = make_jwt(student["student_id"], "student", student["full_name"])

            def http_call():
                client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=30)
                try:
                    headers = {"Cookie": "access_token=" + token} if token else {}
                    client.request("GET", path, headers=headers)
                    response = client.getresponse()
                    body = response.read()
                    if response.status != 200:
                        raise RuntimeError(f"{name}: HTTP {response.status}")
                    return body
                finally:
                    client.close()

            http_call()
            body = http_call().decode("utf-8")
            if student:
                expected_titles = [row["title"] for row in expected]
                rendered = [html.unescape(value) for value in re.findall(
                    r'<th scope="row">(.*?)</th>', body)]
                if rendered != expected_titles:
                    raise RuntimeError(f"{name}: HTTP history differs from SQL")
            else:
                rendered = [int(value) for value in re.findall(r'href="/workshops/([0-9]+)"', body)]
                expected_by_id = {row["workshop_id"]: row for row in expected}
                if sorted(rendered) != sorted(expected_by_id):
                    raise RuntimeError(f"{name}: HTTP catalog differs from SQL")
                ordering = [(expected_by_id[item]["next_run_start"] is None,
                             expected_by_id[item]["next_run_start"] or "",
                             expected_by_id[item]["title"]) for item in rendered]
                if ordering != sorted(ordering):
                    raise RuntimeError(f"{name}: HTTP catalog order differs from SQL")
            sql_times = measure(sql_call)
            http_times = measure(http_call)
            results.append((name, len(expected), sql_times, http_times))
            cur.execute("EXPLAIN " + sql, params)
            explain = cur.fetchall()
            cur.execute("EXPLAIN ANALYZE " + sql, params)
            analyze = cur.fetchall()
            plans.append((name, explain, analyze))
        indexes = {}
        for table in ("Workshop", "WorkshopSession", "EnrollsIn", "Reviews", "WorkshopBan"):
            cur.execute(f"SHOW INDEX FROM `{table}`")
            indexes[table] = cur.fetchall()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
        cur.close()
        conn.close()
    return counts, results, plans, indexes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    container_name = "nfr05-" + secrets.token_hex(5)
    password = secrets.token_hex(24)
    subprocess.run(["docker", "run", "--detach", "--rm", "--pull", "never", "--name", container_name,
                    "--publish", "127.0.0.1::3306", "--env", "MYSQL_ROOT_PASSWORD", "mysql:8.0"],
                   env=dict(os.environ, MYSQL_ROOT_PASSWORD=password), check=True, capture_output=True)
    try:
        port = int(docker("port", container_name, "3306/tcp").rsplit(":", 1)[1])
        for attempt in range(120):
            try:
                probe = mysql.connector.connect(host="127.0.0.1", port=port, user="root", password=password)
                probe.close()
                break
            except mysql.connector.Error:
                time.sleep(.5)
        else:
            raise RuntimeError("Isolated MySQL failed to start")
        one = run_scale(port, password, 1)
        ten = run_scale(port, password, 10)
        lines = ["# NFR-05 benchmark", "", f"Host: {platform.platform()}, {platform.processor()}, "
                 f"{os.cpu_count()} logical CPUs", f"Commit: {subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()}",
                 "MySQL: Docker mysql:8.0.46", "10 warm-ups and 200 sequential runs per scenario.",
                 "SQL times include execute and fetching all rows. HTTP times include the complete response.",
                 "Checks passed for capacity, enrollment status, session dates, orphan enrollments, catalog visibility, HTTP/SQL row order and guest access.",
                 "", "| Table | 1x | 10x | Ratio |", "| --- | ---: | ---: | ---: |"]
        for table in one[0]:
            base, expanded = one[0][table], ten[0][table]
            lines.append(f"| {table} | {base} | {expanded} | {expanded / base if base else 0:.2f} |")
        lines += ["", "| Scale | Scenario | Rows | Type | Min | Max | Mean | Median | p95 | p99 | ≥ 1 s |",
                  "| --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
        passed = True
        for scale, data in ((1, one), (10, ten)):
            for name, rows, sql, http in data[1]:
                for label, values in (("SQL", sql), ("HTTP", http)):
                    lines.append(f"| {scale}x | {name} | {rows} | {label} | " +
                                 " | ".join(f"{v:.3f}" for v in values[:6]) + f" | {values[6]} |")
                if scale == 10 and sql[-1]:
                    passed = False
            lines += [f"\n## {scale}x indexes and plans\n", "```text"]
            for table, indexes in data[3].items():
                lines.append(f"{table}: {indexes}")
            for name, explain, analyze in data[2]:
                lines += [name, str(explain), str(analyze)]
            lines += ["```"]
        lines += ["", f"10x SQL criterion: {'PASS' if passed else 'FAIL'}"]
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Benchmark evidence written to {args.output}")
        return 0 if passed else 1
    finally:
        docker("stop", "--timeout", "10", container_name)


if __name__ == "__main__":
    raise SystemExit(main())
