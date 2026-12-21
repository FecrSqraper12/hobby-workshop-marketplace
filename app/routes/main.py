import re

from flask import Blueprint, abort, g, jsonify, render_template, request

from app.db import query
from app.routes.reviews import review_state

bp = Blueprint("main", __name__)


# A workshop is visible to students when it is approved and published, has no active ban,
# and its instructor is approved and not banned.
VISIBLE_WORKSHOP_SQL = """
    w.approval_status = 'APPROVED'
    AND w.is_published = TRUE
    AND NOT EXISTS (SELECT 1 FROM WorkshopBan b
                    WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL)
    AND EXISTS (SELECT 1 FROM Instructor vi
                WHERE vi.instructor_id = w.instructor_id AND vi.approval_status = 'APPROVED')
    AND NOT EXISTS (SELECT 1 FROM UserBan ub
                    WHERE ub.instructor_id = w.instructor_id AND ub.lifted_at IS NULL)
"""

# A run is open while it has not ended and still has a free seat: the same rule the
# enrollment page uses. The "next session" shown for a workshop is its earliest open run.
OPEN_RUN_SQL = """
    s.workshop_id = w.workshop_id
    AND s.end_date >= CURRENT_DATE
    AND s.capacity > (SELECT COUNT(*) FROM EnrollsIn e
                      WHERE e.session_id = s.session_id AND e.status = 'ACTIVE')
"""

# Start date, schedule and free seats of that one run. Each subquery picks the same run
# (same filter, same ORDER BY ... LIMIT 1), so the three values always belong together.
NEXT_RUN_COLUMNS_SQL = f"""
    (SELECT s.start_date FROM WorkshopSession s WHERE {OPEN_RUN_SQL}
     ORDER BY s.start_date, s.session_id LIMIT 1) AS next_run_start,
    (SELECT s.schedule FROM WorkshopSession s WHERE {OPEN_RUN_SQL}
     ORDER BY s.start_date, s.session_id LIMIT 1) AS schedule,
    (SELECT s.capacity - (SELECT COUNT(*) FROM EnrollsIn e
                          WHERE e.session_id = s.session_id AND e.status = 'ACTIVE')
     FROM WorkshopSession s WHERE {OPEN_RUN_SQL}
     ORDER BY s.start_date, s.session_id LIMIT 1) AS free_seats_next_run
"""

WORKSHOP_REVIEW_SUMMARY_SQL = """
    (SELECT ROUND(AVG(r.rating), 1) FROM Reviews r
     WHERE r.workshop_id = w.workshop_id) AS avg_rating,
    (SELECT COUNT(*) FROM Reviews r
     WHERE r.workshop_id = w.workshop_id) AS review_count
"""

# Q-01 catalog query with request-local parameters instead of MySQL session variables.
# The next session is the earliest open run (OPEN_RUN_SQL).
CATALOG_SQL = f"""
    SELECT w.workshop_id,
           w.title,
           c.name AS category,
           i.full_name AS instructor,
           w.price,
           {NEXT_RUN_COLUMNS_SQL},
           {WORKSHOP_REVIEW_SUMMARY_SQL}
    FROM Workshop w
    JOIN Category c ON c.category_id = w.category_id
    JOIN Instructor i ON i.instructor_id = w.instructor_id
    WHERE {VISIBLE_WORKSHOP_SQL}
      AND (%s IS NULL OR w.category_id = %s)
    ORDER BY next_run_start IS NULL, next_run_start, w.title
"""


WORKSHOP_DETAIL_SQL = f"""
    SELECT w.title, w.description, w.category_id, c.name AS category, i.full_name AS instructor,
           w.price, {WORKSHOP_REVIEW_SUMMARY_SQL}
    FROM Workshop w
    JOIN Category c ON c.category_id = w.category_id
    JOIN Instructor i ON i.instructor_id = w.instructor_id
    WHERE w.workshop_id = %s AND {VISIBLE_WORKSHOP_SQL}
"""

WORKSHOP_SESSIONS_SQL = """
    SELECT s.session_id, s.start_date, s.end_date, s.schedule, s.venue, s.capacity,
           (st.student_id IS NOT NULL AND existing.student_id IS NULL
            AND s.end_date >= CURRENT_DATE) AS can_enroll,
           s.capacity - (SELECT COUNT(*) FROM EnrollsIn e
                         WHERE e.session_id = s.session_id AND e.status = 'ACTIVE') AS free_seats
    FROM WorkshopSession s
    LEFT JOIN Student st ON st.student_id = %s AND st.is_verified = TRUE
    LEFT JOIN EnrollsIn existing ON existing.student_id = st.student_id AND existing.session_id = s.session_id
    WHERE s.workshop_id = %s
    ORDER BY s.start_date, s.session_id
"""

WORKSHOP_REVIEWS_SQL = """
    SELECT r.student_id, st.full_name, r.rating, r.comment, r.reviewed_at
    FROM Reviews r
    JOIN Student st ON st.student_id = r.student_id
    WHERE r.workshop_id = %s
    ORDER BY r.reviewed_at DESC, r.student_id
"""


# Q-02 (sql/queries/q02_keyword_search.sql): keyword search, optionally within a
# category, best-rated first. Like the catalog query, it adds the next open
# session (start date, schedule, free seats) for the result rows.
SEARCH_SQL = f"""
    SELECT w.workshop_id,
           w.title,
           c.name                  AS category,
           i.full_name             AS instructor,
           w.price,
           ROUND(AVG(r.rating), 2) AS avg_rating,
           COUNT(r.rating)         AS review_count,
           {NEXT_RUN_COLUMNS_SQL}
    FROM Workshop w
    JOIN Category c     ON c.category_id = w.category_id
    JOIN Instructor i   ON i.instructor_id = w.instructor_id
    LEFT JOIN Reviews r ON r.workshop_id = w.workshop_id
    WHERE {VISIBLE_WORKSHOP_SQL}
      AND (w.title LIKE CONCAT('%%', %s, '%%')
           OR w.description LIKE CONCAT('%%', %s, '%%'))
      AND (%s IS NULL OR w.category_id = %s)
    GROUP BY w.workshop_id, w.title, c.name, i.full_name, w.price
    ORDER BY avg_rating IS NULL, avg_rating DESC, review_count DESC, w.title
"""

SEARCH_MAX_LENGTH = 100

# Q-03 (sql/queries/q03_category_ranking.sql): the visible workshops of each category,
# best average rating first and unreviewed workshops last. The Flask version also returns
# the instructor so the page can show it; the page keeps the top TOP_PER_CATEGORY rows.
CATEGORY_RANKING_SQL = f"""
    SELECT c.category_id,
           c.name                  AS category,
           w.workshop_id,
           w.title,
           i.full_name             AS instructor,
           w.price,
           ROUND(AVG(r.rating), 2) AS avg_rating,
           COUNT(r.rating)         AS review_count
    FROM Category c
    JOIN Workshop w     ON w.category_id = c.category_id
    JOIN Instructor i   ON i.instructor_id = w.instructor_id
    LEFT JOIN Reviews r ON r.workshop_id = w.workshop_id
    WHERE {VISIBLE_WORKSHOP_SQL}
    GROUP BY c.category_id, c.name, w.workshop_id, w.title, i.full_name, w.price
    ORDER BY c.name, AVG(r.rating) IS NULL, avg_rating DESC, review_count DESC, w.title
"""
TOP_PER_CATEGORY = 3


def like_escape(text):
    """Make % and _ in the user's keyword match literally inside LIKE."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

def table_counts():
    tables = query(
        "SELECT TABLE_NAME AS name FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() ORDER BY TABLE_NAME"
    )
    # Table names come from information_schema, not from user input.
    return [
        {"name": t["name"], "rows": query(f"SELECT COUNT(*) AS n FROM `{t['name']}`", one=True)["n"]}
        for t in tables
    ]


# Visible workshops per category, with the catalog's visibility rules
# (VISIBLE_WORKSHOP_SQL). Categories with none still appear.
CATEGORY_COUNTS_SQL = f"""
    SELECT c.category_id, c.name, COUNT(w.workshop_id) AS workshop_count
    FROM Category c
    LEFT JOIN Workshop w
           ON w.category_id = c.category_id
          AND {VISIBLE_WORKSHOP_SQL}
    GROUP BY c.category_id, c.name
    ORDER BY c.name
"""


@bp.route("/")
def index():
    categories = query(CATEGORY_COUNTS_SQL)
    total = sum(c["workshop_count"] for c in categories)
    return render_template("index.html", categories=categories, total=total)


@bp.get("/top-rated")
def top_rated():
    groups = []
    for row in query(CATEGORY_RANKING_SQL):
        if not groups or groups[-1]["category_id"] != row["category_id"]:
            groups.append({"category_id": row["category_id"], "category": row["category"],
                           "workshops": [], "total": 0})
        group = groups[-1]
        group["total"] += 1
        if len(group["workshops"]) < TOP_PER_CATEGORY:
            group["workshops"].append(row)
    return render_template("top_rated.html", groups=groups, top=TOP_PER_CATEGORY)


@bp.get("/catalog")
def catalog():
    categories = query("SELECT category_id, name FROM Category ORDER BY name")
    category_ids = {str(category["category_id"]): category["category_id"] for category in categories}
    requested_ids = request.args.getlist("category_id")
    requested_id = request.args.get("category_id", "")
    category_id = category_ids.get(requested_id)
    if len(requested_ids) > 1 or (requested_id and category_id is None):
        return render_template("catalog.html", categories=categories, invalid_category=True), 400

    workshops = query(CATALOG_SQL, (category_id, category_id))
    return render_template(
        "catalog.html", categories=categories, category_id=category_id, workshops=workshops
    )


@bp.get("/search")
def search():
    keyword = " ".join(request.args.get("q", "").split())
    categories = query("SELECT category_id, name FROM Category ORDER BY name")
    category_ids = {str(c["category_id"]): c["category_id"] for c in categories}
    requested_id = request.args.get("category_id", "")
    category_id = category_ids.get(requested_id)

    error = None
    if requested_id and category_id is None:
        error = "Choose a valid category or search all categories."
    elif len(keyword) > SEARCH_MAX_LENGTH:
        error = f"Use at most {SEARCH_MAX_LENGTH} characters."
    if error or not keyword:
        return render_template(
            "search.html", keyword=keyword, categories=categories, category_id=None,
            results=[], error=error,
        ), (400 if error else 200)

    pattern = like_escape(keyword)
    results = query(SEARCH_SQL, (pattern, pattern, category_id, category_id))
    return render_template(
        "search.html", keyword=keyword, categories=categories, category_id=category_id,
        results=results, error=None,
    )

@bp.get("/workshops/<workshop_id>")
def workshop_detail(workshop_id):
    if not re.fullmatch(r"[1-9][0-9]{0,9}", workshop_id):
        abort(404)

    workshop_id = int(workshop_id)
    params = (workshop_id,)
    workshop = query(WORKSHOP_DETAIL_SQL, params, one=True)
    if workshop is None:
        abort(404)

    student_id = g.user["id"] if g.user and g.user["role"] == "student" else None
    sessions = query(WORKSHOP_SESSIONS_SQL, (student_id, workshop_id))
    reviews = query(WORKSHOP_REVIEWS_SQL, params)
    in_wishlist = student_id is not None and query(
        "SELECT 1 FROM Wishlists WHERE student_id = %s AND workshop_id = %s",
        (student_id, workshop_id),
        one=True,
    ) is not None
    return render_template(
        "workshop_detail.html", workshop=workshop, sessions=sessions, reviews=reviews,
        workshop_id=int(workshop_id), review_state=review_state(int(workshop_id)),
        in_wishlist=in_wishlist,
    )


@bp.route("/health")
def health():
    version = query("SELECT VERSION() AS version", one=True)["version"]
    return jsonify(status="ok", database="connected", mysql_version=version, tables=table_counts())
