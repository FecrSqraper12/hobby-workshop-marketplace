"""Measure NFR-02 over loopback HTTP with an isolated, seeded MySQL container."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import http.client
from importlib.metadata import version
from math import ceil
import os
from pathlib import Path
import platform
import re
import secrets
from statistics import mean, median
import subprocess
from threading import Thread
import time
from urllib.parse import urlencode

from mysql.connector import Error
from werkzeug.serving import WSGIRequestHandler, make_server

from app import create_app
from app.config import Config
from app.db import connect, query
from app.routes.main import CATALOG_SQL, SEARCH_SQL
from scripts.init_db import RANDOM_SEED, TABLE_ORDER, create_tables, seed_tables
from seed.workshop import TOPICS

DATABASE = "nfr02_benchmark"
LOOPBACK = "127.0.0.1"
IMAGE = "mysql:8.0"
WARMUPS = 10
REQUESTS = 200
THRESHOLD_MS = 2000
MIN_SUCCESS_PERCENT = 95
WORKSHOP_LINK = re.compile(rb'href="/workshops/([0-9]+)"')

VISIBLE = """
    w.approval_status = 'APPROVED' AND w.is_published = TRUE
    AND w.workshop_id NOT IN (SELECT workshop_id FROM WorkshopBan WHERE lifted_at IS NULL)
"""

SEARCH_REFERENCE = f"""
    WITH matches AS (
        SELECT w.workshop_id, w.title, ROUND(AVG(r.rating), 2) AS rating, COUNT(r.rating) AS reviews
        FROM Workshop w
        LEFT JOIN Reviews r ON r.workshop_id = w.workshop_id
        WHERE {VISIBLE}
          AND (w.title LIKE %s OR w.description LIKE %s)
          AND (%s IS NULL OR w.category_id = %s)
        GROUP BY w.workshop_id, w.title
    )
    SELECT workshop_id, DENSE_RANK() OVER (ORDER BY rating DESC, reviews DESC, title) AS result_rank
    FROM matches
"""

CATALOG_REFERENCE = f"""
    WITH matches AS (
        SELECT w.workshop_id, w.title, MIN(s.start_date) AS next_start
        FROM Workshop w
        LEFT JOIN WorkshopSession s ON s.workshop_id = w.workshop_id AND s.start_date >= CURRENT_DATE
        WHERE {VISIBLE} AND w.category_id = %s
        GROUP BY w.workshop_id, w.title
    )
    SELECT workshop_id, DENSE_RANK() OVER (ORDER BY next_start IS NULL, next_start, title) AS result_rank
    FROM matches
"""


@dataclass
class Scenario:
    name: str
    url: str
    sql: str
    params: tuple
    ranks: dict


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=30).strip()


def wait_for_mysql(config):
    deadline = time.monotonic() + 60
    while True:
        try:
            return connect(config)
        except Error:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


@contextmanager
def benchmark_database():
    name = "kindling-nfr02-" + secrets.token_hex(5)
    password = secrets.token_hex(24)
    subprocess.run(
        ["docker", "run", "--detach", "--rm", "--pull", "never", "--name", name,
         "--publish", "127.0.0.1::3306", "--env", "MYSQL_ROOT_PASSWORD", "--env",
         "MYSQL_DATABASE=" + DATABASE, IMAGE, "--character-set-server=utf8mb4",
         "--collation-server=utf8mb4_unicode_ci"],
        env=dict(os.environ, MYSQL_ROOT_PASSWORD=password),
        check=True, capture_output=True, timeout=60,
    )
    try:
        port = int(docker("port", name, "3306/tcp").rsplit(":", 1)[1])

        class BenchmarkConfig(Config):
            DEBUG = False
            TESTING = False
            SECRET_KEY = secrets.token_hex(32)
            MYSQL_HOST = LOOPBACK
            MYSQL_PORT = port
            MYSQL_DATABASE = DATABASE
            MYSQL_USER = "root"
            MYSQL_PASSWORD = password

        with wait_for_mysql(BenchmarkConfig) as conn:
            create_tables(conn)
            seed_tables(conn, scale=1)
        yield create_app(BenchmarkConfig)
    finally:
        docker("stop", "--timeout", "10", name)


class QuietHTTPHandler(WSGIRequestHandler):
    def log_request(self, code="-", size="-"):
        pass


@contextmanager
def http_server(app):
    server = make_server(LOOPBACK, 0, app, threaded=True, request_handler=QuietHTTPHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def search_scenario(name, keyword, category_id=None):
    pattern = "%" + keyword + "%"
    reference = query(SEARCH_REFERENCE, (pattern, pattern, category_id, category_id))
    params = {"q": keyword}
    if category_id is not None:
        params["category_id"] = category_id
    return Scenario(
        name, "/search?" + urlencode(params), SEARCH_SQL, (keyword, keyword, category_id, category_id),
        {row["workshop_id"]: row["result_rank"] for row in reference},
    )


def scenarios():
    category = query(f"""
        SELECT c.category_id, c.name, COUNT(*) AS workshop_count
        FROM Category c JOIN Workshop w ON w.category_id = c.category_id
        WHERE {VISIBLE}
        GROUP BY c.category_id, c.name
        ORDER BY workshop_count DESC, c.category_id LIMIT 1
    """, one=True)
    category_id = category["category_id"]
    common = search_scenario("Common keyword", "workshop")
    candidates = (search_scenario("Rare keyword", topic.lower())
                  for topics in TOPICS.values() for topic in topics)
    rare = min((candidate for candidate in candidates if candidate.ranks), key=lambda s: len(s.ranks))
    empty = search_scenario("No matches", "kindling-nfr02-no-match-8f41")
    catalog = Scenario(
        f"Category filter ({category['name']})", "/catalog?" + urlencode({"category_id": category_id}),
        CATALOG_SQL, (category_id, category_id),
        {row["workshop_id"]: row["result_rank"] for row in query(CATALOG_REFERENCE, (category_id,))},
    )
    combined = search_scenario("Keyword and category", "workshop", category_id)
    if len(common.ranks) < 10 or not 0 < len(rare.ranks) < len(common.ranks) or empty.ranks:
        raise RuntimeError("The seed data did not produce distinct common, rare and empty scenarios.")
    if not catalog.ranks or not combined.ranks:
        raise RuntimeError("The seed data did not produce matches for the category scenarios.")
    return [common, rare, empty, catalog, combined]


def request_sample(port, scenario):
    connection = http.client.HTTPConnection(LOOPBACK, port, timeout=10)
    started = time.perf_counter()
    try:
        connection.request("GET", scenario.url)
        response = connection.getresponse()
        body = response.read()
        elapsed_ms = (time.perf_counter() - started) * 1000
    except (OSError, http.client.HTTPException) as error:
        return (time.perf_counter() - started) * 1000, type(error).__name__
    finally:
        connection.close()

    if response.status != 200:
        return elapsed_ms, f"HTTP {response.status}"
    ids = [int(item) for item in WORKSHOP_LINK.findall(body)]
    if sorted(ids) != sorted(scenario.ranks):
        return elapsed_ms, "Unexpected workshop IDs"
    ranks = [scenario.ranks[item] for item in ids]
    if ranks != sorted(ranks):
        return elapsed_ms, "Unexpected workshop order"
    if not ids and b"No workshops match" not in body:
        return elapsed_ms, "Missing empty state"
    return elapsed_ms, None


def measure(port, scenario):
    for _ in range(WARMUPS):
        request_sample(port, scenario)
    return [request_sample(port, scenario) for _ in range(REQUESTS)]


def results_row(scenario, samples):
    times = sorted(duration for duration, _ in samples)
    errors = sum(error is not None for _, error in samples)
    within_limit = sum(duration <= THRESHOLD_MS and error is None for duration, error in samples)
    percent = within_limit * 100 / len(samples)
    verdict = "PASS" if percent >= MIN_SUCCESS_PERCENT else "FAIL"
    timing = [times[0], times[-1], mean(times), median(times),
              times[ceil(len(times) * 0.95) - 1], times[ceil(len(times) * 0.99) - 1]]
    cells = [scenario.name, f"`{scenario.url}`", len(scenario.ranks), len(samples), len(samples) - errors,
             errors, *(f"{value:.3f}" for value in timing), f"{percent:.1f}%", verdict]
    return "| " + " | ".join(map(str, cells)) + " |", verdict == "PASS"


def sql_diagnostics(cases, failed):
    lines = ["### Indexes", "", "| Table | Key and columns |", "| --- | --- |"]
    for table in ("Category", "Workshop", "WorkshopSession", "EnrollsIn", "Reviews", "WorkshopBan", "Instructor"):
        keys = {}
        for row in query(f"SHOW INDEX FROM `{table}`"):
            keys.setdefault(row["Key_name"], {})[row["Seq_in_index"]] = row["Column_name"]
        indexes = [f"`{key}({', '.join(columns[i] for i in sorted(columns))})`" for key, columns in keys.items()]
        lines.append(f"| {table} | {', '.join(indexes)} |")
    lines.extend(["", "### Query plans", ""])
    for scenario in cases:
        lines.extend([f"#### {scenario.name}", "", "| Select type | Table | Access | Key | Rows | Extra |",
                      "| --- | --- | --- | --- | ---: | --- |"])
        for row in query("EXPLAIN " + scenario.sql, scenario.params):
            cells = (row[k] for k in ("select_type", "table", "type", "key", "rows", "Extra"))
            lines.append("| " + " | ".join(str(x) if x is not None else "—" for x in cells) + " |")
        if scenario.name in failed:
            lines.extend(["", "```text"])
            for row in query("EXPLAIN ANALYZE " + scenario.sql, scenario.params):
                lines.extend(row["EXPLAIN"].rstrip().splitlines())
            lines.append("```")
        lines.append("")
    return lines


def cpu_name():
    if platform.system() == "Windows":
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    return platform.processor() or platform.machine()


def run():
    host = docker("info", "--format", "{{.ServerVersion}};{{.NCPU}};{{.MemTotal}}").split(";")
    image_id = docker("image", "inspect", IMAGE, "--format", "{{.Id}}")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    with benchmark_database() as app:
        with app.app_context():
            db = query("SELECT VERSION() AS version, @@collation_database AS collation", one=True)
            counts = [(table, query(f"SELECT COUNT(*) AS count FROM `{table}`", one=True)["count"])
                      for table, _ in TABLE_ORDER]
            cases = scenarios()
        with http_server(app) as port:
            samples = [(case, measure(port, case)) for case in cases]
        rows, failed = [], []
        for case, sample in samples:
            row, passed = results_row(case, sample)
            rows.append(row)
            if not passed:
                failed.append(case.name)
            for error in sorted({error for _, error in sample if error is not None}):
                rows.append(f"| {case.name} error | {error} | | | | | | | | | | | | |")
        with app.app_context():
            diagnostics = sql_diagnostics(cases, failed)
    return report(host, image_id, commit, db, counts, rows, diagnostics), not failed


def report(host, image_id, commit, db, counts, rows, diagnostics):
    lines = [
        "# NFR-02 search and filtering benchmark", "",
        "Target from [Issue #42](https://github.com/FecrSqraper12/hobby-workshop-marketplace/issues/42). "
        "At least 95% of requests must return successfully within 2 seconds in each scenario.", "",
        "## Reproduction", "", "```powershell",
        r".\.venv\Scripts\python.exe -m scripts.benchmark_search --output docs/performance/nfr-02.md",
        "```", "",
        "Run from the repository root with the project Python dependencies installed, Docker running, "
        "and the local `mysql:8.0` image available. The benchmark creates a disposable container with "
        "a random name and an ephemeral loopback port, seeds a new schema, and removes the container on exit.",
        "",
        "## Environment", "",
        f"- UTC date and time `{datetime.now(timezone.utc).isoformat(timespec='seconds')}`",
        f"- Application commit `{commit}`",
        f"- Host {platform.platform()} with {cpu_name()} and {os.cpu_count()} logical CPUs",
        f"- Docker {host[0]} with {host[1]} CPUs and {int(host[2]) / 2**30:.1f} GiB assigned",
        f"- MySQL {db['version']} with {db['collation']}. Image `{image_id}`",
        f"- Python {platform.python_version()}, Flask {version('Flask')}, "
        f"mysql-connector-python {version('mysql-connector-python')}",
        f"- Standard 1× repository seed with RNG seed {RANDOM_SEED}. {len(counts)} tables, "
        f"{sum(count for _, count in counts):,} rows total",
        "",
        "| Table | Rows |", "| --- | ---: |", *(f"| {name} | {count:,} |" for name, count in counts),
        "",
        "## HTTP results", "",
        f"Guest GET requests over loopback to the running Flask app, one request at a time. "
        f"Each scenario had {WARMUPS} warm-ups followed by {REQUESTS} measured requests. "
        "Timing spans TCP connection, request, Flask and MySQL work, and the full response body. "
        "Result validation runs after the timer and checks HTTP 200, visible workshop IDs, order "
        "with ties allowed, and the empty-state message. HTTP and validation failures count against the "
        "two-second success rate. Percentiles use nearest rank. Latency includes every measured attempt.",
        "",
        "| Scenario | Endpoint | Rows | Requests | OK | Errors | Min (ms) | Max (ms) | Mean (ms) | "
        "Median (ms) | p95 (ms) | p99 (ms) | OK ≤ 2 s | Result |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        *rows, "", "## MySQL diagnostics", "",
        "Plans use the Flask SQL and identical parameters. EXPLAIN output is diagnostic and is excluded from HTTP timings.",
        "", *diagnostics,
    ]
    return "\n".join(lines).rstrip() + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write Markdown evidence to this file")
    args = parser.parse_args()
    evidence, passed = run()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(evidence, encoding="utf-8")
    else:
        print(evidence, end="")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
