from flask import Blueprint, jsonify, render_template, request

from app.db import query

bp = Blueprint("main", __name__)


# Q-01 catalog query with request-local parameters instead of MySQL session variables.
CATALOG_SQL = """
    SELECT w.title,
           c.name AS category,
           i.full_name AS instructor,
           w.price,
           (SELECT MIN(s.start_date)
            FROM WorkshopSession s
            WHERE s.workshop_id = w.workshop_id
              AND s.start_date >= CURRENT_DATE) AS next_run_start,
           (SELECT s.capacity - (SELECT COUNT(*) FROM EnrollsIn e
                                 WHERE e.session_id = s.session_id AND e.status = 'ACTIVE')
            FROM WorkshopSession s
            WHERE s.workshop_id = w.workshop_id
              AND s.start_date >= CURRENT_DATE
            ORDER BY s.start_date, s.session_id
            LIMIT 1) AS free_seats_next_run,
           (SELECT ROUND(AVG(r.rating), 1) FROM Reviews r
            WHERE r.workshop_id = w.workshop_id) AS avg_rating,
           (SELECT COUNT(*) FROM Reviews r
            WHERE r.workshop_id = w.workshop_id) AS review_count
    FROM Workshop w
    JOIN Category c ON c.category_id = w.category_id
    JOIN Instructor i ON i.instructor_id = w.instructor_id
    WHERE w.approval_status = 'APPROVED'
      AND w.is_published = TRUE
      AND NOT EXISTS (SELECT 1 FROM WorkshopBan b
                      WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL)
      AND (%s IS NULL OR w.category_id = %s)
    ORDER BY next_run_start IS NULL, next_run_start, w.title
"""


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


@bp.route("/")
def index():
    version = query("SELECT VERSION() AS version", one=True)["version"]
    return render_template("index.html", version=version, tables=table_counts())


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


@bp.route("/health")
def health():
    version = query("SELECT VERSION() AS version", one=True)["version"]
    return jsonify(status="ok", database="connected", mysql_version=version)
