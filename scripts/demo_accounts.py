"""Print test accounts for every role from the current database.

    python -m scripts.demo_accounts

Run it after python -m scripts.init_db --seed. All seeded accounts use the password in
seed/common.py (DEMO_PASSWORD). Which seeded students and instructors are banned or
unverified depends on the generated data, so the accounts are looked up here instead of
being listed by hand.
"""
from app.config import Config
from app.db import connect
from seed.common import DEMO_PASSWORD

NOT_BANNED_STUDENT = "NOT EXISTS (SELECT 1 FROM UserBan b WHERE b.student_id = s.student_id AND b.lifted_at IS NULL)"
NOT_BANNED_INSTRUCTOR = "NOT EXISTS (SELECT 1 FROM UserBan b WHERE b.instructor_id = i.instructor_id AND b.lifted_at IS NULL)"
VISIBLE = """w.approval_status = 'APPROVED' AND w.is_published = TRUE
    AND NOT EXISTS (SELECT 1 FROM WorkshopBan wb WHERE wb.workshop_id = w.workshop_id AND wb.lifted_at IS NULL)"""

ACCOUNTS = [
    ("Admin", "/admin-login",
     "SELECT email FROM Admin ORDER BY admin_id LIMIT 1"),
    ("Instructor (approved, with published workshops)", "/login",
     f"""SELECT i.email FROM Instructor i
         WHERE i.approval_status = 'APPROVED' AND i.is_verified AND {NOT_BANNED_INSTRUCTOR}
           AND (SELECT COUNT(*) FROM Workshop w WHERE w.instructor_id = i.instructor_id AND {VISIBLE}) >= 2
         ORDER BY i.instructor_id LIMIT 1"""),
    ("Instructor (waiting for approval)", "/login",
     f"""SELECT i.email FROM Instructor i
         WHERE i.approval_status = 'PENDING' AND i.is_verified AND {NOT_BANNED_INSTRUCTOR}
         ORDER BY i.instructor_id LIMIT 1"""),
    ("Student (enrollments, wishlist, workshops to review)", "/login",
     f"""SELECT s.email FROM Student s
         WHERE s.is_verified AND {NOT_BANNED_STUDENT}
           AND EXISTS (SELECT 1 FROM Wishlists wl WHERE wl.student_id = s.student_id)
           AND EXISTS (SELECT 1 FROM EnrollsIn e JOIN WorkshopSession ws ON ws.session_id = e.session_id
                       WHERE e.student_id = s.student_id AND e.status = 'ACTIVE' AND ws.end_date >= CURRENT_DATE)
           AND EXISTS (SELECT 1 FROM EnrollsIn e JOIN WorkshopSession ws ON ws.session_id = e.session_id
                       WHERE e.student_id = s.student_id AND ws.start_date <= CURRENT_DATE
                         AND NOT EXISTS (SELECT 1 FROM Reviews r
                                         WHERE r.student_id = s.student_id AND r.workshop_id = ws.workshop_id))
         ORDER BY s.student_id LIMIT 1"""),
    ("Student (e-mail not verified: login is refused)", "/login",
     f"SELECT s.email FROM Student s WHERE NOT s.is_verified AND {NOT_BANNED_STUDENT} ORDER BY s.student_id LIMIT 1"),
    ("Student (banned: login is refused)", "/login",
     """SELECT s.email FROM Student s
         WHERE s.is_verified
           AND EXISTS (SELECT 1 FROM UserBan b WHERE b.student_id = s.student_id AND b.lifted_at IS NULL)
         ORDER BY s.student_id LIMIT 1"""),
]


def main():
    conn = connect(Config)
    cur = conn.cursor()
    print(f"Password for every account below: {DEMO_PASSWORD}\n")
    width = max(len(label) for label, _, _ in ACCOUNTS)
    for label, page, sql in ACCOUNTS:
        cur.execute(sql)
        row = cur.fetchone()
        print(f"{label:<{width}}  {page:<12}  {row[0] if row else '(none in this data)'}")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
