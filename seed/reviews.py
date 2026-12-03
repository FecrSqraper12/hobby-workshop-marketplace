from datetime import datetime, time

from seed.common import NOW, fetch_all, insert_many, random_datetime, weighted_choice

COUNT = 1200
COMMENTS = {
    5: ["Fantastic workshop, I learned a lot!", "The instructor was patient and inspiring.",
        "Absolutely loved it, highly recommended."],
    4: ["Very good class with a friendly atmosphere.", "Well organized and fun, would join again.",
        "Great content, the venue could be a bit bigger."],
    3: ["It was okay, but the pace was a bit slow.", "Decent workshop, expected more practice time.",
        "Good for beginners, not much new for me."],
    2: ["The class felt rushed and disorganized.", "Materials were missing in several sessions."],
    1: ["Very disappointing experience.", "Not worth the price."],
}


def seed(conn, fake, rng, scale):
    pairs = fetch_all(
        conn,
        "SELECT e.student_id, s.workshop_id, MIN(e.enrolled_at) AS enrolled_at, "
        "MIN(s.start_date) AS start_date "
        "FROM EnrollsIn e JOIN WorkshopSession s ON s.session_id = e.session_id "
        "WHERE s.start_date <= CURDATE() GROUP BY e.student_id, s.workshop_id",
    )
    rng.shuffle(pairs)
    rows = []
    for p in pairs[: COUNT * scale]:
        rating = weighted_choice(rng, [(5, 32), (4, 35), (3, 20), (2, 8), (1, 5)])
        earliest = max(p["enrolled_at"], datetime.combine(p["start_date"], time(9, 0)))
        rows.append((
            p["student_id"],
            p["workshop_id"],
            rating,
            rng.choice(COMMENTS[rating]) if rng.random() < 0.85 else None,
            random_datetime(rng, earliest, NOW),
        ))
    insert_many(
        conn,
        "INSERT INTO Reviews (student_id, workshop_id, rating, comment, reviewed_at) "
        "VALUES (%s, %s, %s, %s, %s)",
        rows,
    )
