from seed.common import NOW, fetch_all, insert_many, random_datetime

COUNT = 8
REASONS = [
    "Misleading workshop content.",
    "Inappropriate description.",
    "Repeated complaints from participants.",
    "Copyright violation in workshop materials.",
]


def seed(conn, fake, rng, scale):
    admin_ids = [r["admin_id"] for r in fetch_all(conn, "SELECT admin_id FROM Admin")]
    workshops = fetch_all(
        conn, "SELECT workshop_id, created_at FROM Workshop WHERE approval_status = 'APPROVED'"
    )
    rows = []
    for w in rng.sample(workshops, min(COUNT * scale, len(workshops))):
        banned = random_datetime(rng, w["created_at"], NOW)
        lifted = rng.random() < 1 / 3
        rows.append((
            rng.choice(admin_ids),
            w["workshop_id"],
            rng.choice(REASONS),
            banned,
            random_datetime(rng, banned, NOW) if lifted else None,
            rng.choice(admin_ids) if lifted else None,
        ))
    insert_many(
        conn,
        "INSERT INTO WorkshopBan (admin_id, workshop_id, reason, banned_at, lifted_at, lifted_by_admin_id) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        rows,
    )
