from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

# Every seeded account can log in with this password (demo data only).
DEMO_PASSWORD = "Password123!"
# Hashed once: hashing thousands of passwords one by one would make seeding slow.
DEMO_PASSWORD_HASH = generate_password_hash(DEMO_PASSWORD)

NOW = datetime.now().replace(microsecond=0)


def fetch_all(conn, sql, params=()):
    """Return all rows of a SELECT as a list of dicts."""
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    return rows


def insert_many(conn, sql, rows):
    """Insert many rows with one executemany call."""
    if not rows:
        return
    cur = conn.cursor()
    cur.executemany(sql, rows)
    cur.close()


def random_datetime(rng, start, end):
    """Random datetime between start and end (inclusive); returns start if end <= start."""
    if end <= start:
        return start
    seconds = int((end - start).total_seconds())
    return start + timedelta(seconds=rng.randint(0, seconds))


def weighted_choice(rng, options):
    """options: list of (value, weight) pairs."""
    values, weights = zip(*options)
    return rng.choices(values, weights=weights, k=1)[0]
