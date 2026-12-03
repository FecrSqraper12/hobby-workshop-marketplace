from seed.common import DEMO_PASSWORD_HASH, insert_many

ADMINS = [
    ("Alice Morgan", "admin1@hobbyworkshop.example"),
    ("Brian Carter", "admin2@hobbyworkshop.example"),
    ("Chloe Bennett", "admin3@hobbyworkshop.example"),
]


def seed(conn, fake, rng, scale):
    insert_many(
        conn,
        "INSERT INTO Admin (full_name, email, password_hash) VALUES (%s, %s, %s)",
        [(name, email, DEMO_PASSWORD_HASH) for name, email in ADMINS],
    )
