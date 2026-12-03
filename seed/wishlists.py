"""Seed Wishlists: ~1000 x scale distinct (student, visible workshop) pairs. Owner: Yahya Ara"""
from seed.common import NOW, fetch_all, insert_many, random_datetime

COUNT = 1000


def seed(conn, fake, rng, scale):
    students = fetch_all(conn, "SELECT student_id, registered_at FROM Student")
    workshops = fetch_all(
        conn,
        "SELECT workshop_id, created_at FROM Workshop "
        "WHERE approval_status = 'APPROVED' AND is_published = TRUE",
    )
    target = min(COUNT * scale, len(students) * len(workshops))
    seen, rows = set(), []
    while len(rows) < target:
        st, w = rng.choice(students), rng.choice(workshops)
        if (st["student_id"], w["workshop_id"]) in seen:
            continue
        seen.add((st["student_id"], w["workshop_id"]))
        rows.append((
            st["student_id"],
            w["workshop_id"],
            random_datetime(rng, max(st["registered_at"], w["created_at"]), NOW),
        ))
    insert_many(conn, "INSERT INTO Wishlists (student_id, workshop_id, added_at) VALUES (%s, %s, %s)", rows)
