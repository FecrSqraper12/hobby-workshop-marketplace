from datetime import datetime, time

from seed.common import NOW, fetch_all, insert_many, random_datetime, weighted_choice

COUNT = 3000
METHODS = [("CREDIT_CARD", 50), ("DEBIT_CARD", 30), ("BANK_TRANSFER", 20)]


def seed(conn, fake, rng, scale):
    sessions = fetch_all(
        conn,
        "SELECT s.session_id, s.end_date, s.capacity, s.created_at, w.price "
        "FROM WorkshopSession s JOIN Workshop w ON w.workshop_id = s.workshop_id "
        "WHERE w.approval_status = 'APPROVED' AND w.is_published = TRUE",
    )
    students = fetch_all(conn, "SELECT student_id, registered_at FROM Student")
    if not students:
        return

    rng.shuffle(sessions)
    target = COUNT * scale
    rows = []
    for s in sessions:
        if len(rows) >= target:
            break
        latest = min(NOW, datetime.combine(s["end_date"], time(23, 59)))
        sample_limit = min(len(students), s["capacity"])
        for st in rng.sample(students, rng.randint(1, sample_limit)):
            earliest = max(s["created_at"], st["registered_at"])
            if earliest >= latest:
                continue
            enrolled = random_datetime(rng, earliest, latest)
            dropped = rng.random() < 0.10 and enrolled < latest
            rows.append((
                st["student_id"],
                s["session_id"],
                enrolled,
                s["price"],
                weighted_choice(rng, METHODS),
                "DROPPED" if dropped else "ACTIVE",
                random_datetime(rng, enrolled, latest) if dropped else None,
            ))
    insert_many(
        conn,
        "INSERT INTO EnrollsIn (student_id, session_id, enrolled_at, amount_paid, payment_method, "
        "status, dropped_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        rows[:target],
    )
