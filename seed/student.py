from datetime import timedelta

from seed.common import DEMO_PASSWORD_HASH, NOW, insert_many, random_datetime

COUNT = 500


def seed(conn, fake, rng, scale):
    rows = []
    for i in range(1, COUNT * scale + 1):
        first, last = fake.first_name(), fake.last_name()
        email = f"{first}.{last}{i}@example.com".lower()
        rows.append((
            f"{first} {last}",
            email,
            DEMO_PASSWORD_HASH,
            rng.random() < 0.9,
            random_datetime(rng, NOW - timedelta(days=365), NOW),
        ))
    insert_many(
        conn,
        "INSERT INTO Student (full_name, email, password_hash, is_verified, registered_at) "
        "VALUES (%s, %s, %s, %s, %s)",
        rows,
    )
