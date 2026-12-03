from seed.common import NOW, fetch_all, insert_many, random_datetime

COUNT = 15
REASONS = [
    "Scamming other users.",
    "Repeatedly disturbing the class environment.",
    "Harassing other participants.",
    "Creating fake reviews.",
    "Abusive language in messages.",
]


def seed(conn, fake, rng, scale):
    admin_ids = [r["admin_id"] for r in fetch_all(conn, "SELECT admin_id FROM Admin")]
    students = fetch_all(conn, "SELECT student_id AS id, registered_at FROM Student")
    instructors = fetch_all(conn, "SELECT instructor_id AS id, registered_at FROM Instructor")
    total = COUNT * scale
    n_instructors = min(total // 3, len(instructors))
    targets = [("student", t) for t in rng.sample(students, min(total - n_instructors, len(students)))]
    targets += [("instructor", t) for t in rng.sample(instructors, n_instructors)]
    rows = []
    for kind, t in targets:
        banned = random_datetime(rng, t["registered_at"], NOW)
        lifted = rng.random() < 1 / 3
        rows.append((
            rng.choice(admin_ids),
            t["id"] if kind == "student" else None,
            t["id"] if kind == "instructor" else None,
            rng.choice(REASONS),
            banned,
            random_datetime(rng, banned, NOW) if lifted else None,
            rng.choice(admin_ids) if lifted else None,
        ))
    insert_many(
        conn,
        "INSERT INTO UserBan (admin_id, student_id, instructor_id, reason, banned_at, lifted_at, "
        "lifted_by_admin_id) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        rows,
    )
