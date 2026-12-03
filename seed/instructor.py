"""Seed Instructor: 60 x scale teacher accounts, ~80% approved / 10% pending / 10% rejected.
Owner: Yahya Ara"""
from datetime import timedelta

from seed.common import DEMO_PASSWORD_HASH, NOW, fetch_all, insert_many, random_datetime, weighted_choice

COUNT = 60


def seed(conn, fake, rng, scale):
    admin_ids = [r["admin_id"] for r in fetch_all(conn, "SELECT admin_id FROM Admin")]
    rows = []
    for i in range(1, COUNT * scale + 1):
        first, last = fake.first_name(), fake.last_name()
        status = weighted_choice(rng, [("APPROVED", 80), ("PENDING", 10), ("REJECTED", 10)])
        rows.append((
            f"{first} {last}",
            f"{first}.{last}.teach{i}@example.com".lower(),
            DEMO_PASSWORD_HASH,
            rng.random() < 0.95,
            # registered 4 to 18 months ago, so their workshops can have past runs
            random_datetime(rng, NOW - timedelta(days=540), NOW - timedelta(days=120)),
            status,
            None if status == "PENDING" else rng.choice(admin_ids),
        ))
    insert_many(
        conn,
        "INSERT INTO Instructor (full_name, email, password_hash, is_verified, registered_at, "
        "approval_status, approval_admin_id) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        rows,
    )
