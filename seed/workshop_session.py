"""Seed WorkshopSession: 1 to 4 runs per workshop (~500 x scale). Owner: Yusuf Taş"""
from datetime import datetime, time, timedelta

from seed.common import NOW, fetch_all, insert_many, random_datetime

DAYS = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]
SLOTS = ["10:00-12:00", "13:00-15:00", "14:00-17:00", "18:00-20:00", "19:00-21:00"]


def seed(conn, fake, rng, scale):
    workshops = fetch_all(conn, "SELECT workshop_id, created_at FROM Workshop")
    today = NOW.date()
    rows = []
    for w in workshops:
        for _ in range(rng.randint(1, 4)):
            # runs start between six months ago and three months ahead
            # (but never before the workshop existed), and last one to three months
            start = today + timedelta(days=rng.randint(-180, 90))
            start = max(start, w["created_at"].date() + timedelta(days=7))
            end = start + timedelta(days=rng.randint(30, 90))
            created = random_datetime(rng, w["created_at"], min(NOW, datetime.combine(start, time(0, 0))))
            rows.append((
                w["workshop_id"],
                start,
                end,
                f"{rng.choice(DAYS)} {rng.choice(SLOTS)}",
                f"{fake.street_address()}, {fake.city()}",
                rng.randint(8, 25),
                created,
            ))
    insert_many(
        conn,
        "INSERT INTO WorkshopSession (workshop_id, start_date, end_date, schedule, venue, capacity, created_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        rows,
    )
