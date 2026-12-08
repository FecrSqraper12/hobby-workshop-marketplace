from flask import Blueprint, jsonify, render_template

from app.db import query

bp = Blueprint("main", __name__)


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
# (approved, published, no active ban). Categories with none still appear.
CATEGORY_COUNTS_SQL = """
    SELECT c.category_id, c.name, COUNT(w.workshop_id) AS workshop_count
    FROM Category c
    LEFT JOIN Workshop w
           ON w.category_id = c.category_id
          AND w.approval_status = 'APPROVED'
          AND w.is_published = TRUE
          AND NOT EXISTS (SELECT 1 FROM WorkshopBan b
                          WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL)
    GROUP BY c.category_id, c.name
    ORDER BY c.name
"""


@bp.route("/")
def index():
    categories = query(CATEGORY_COUNTS_SQL)
    total = sum(c["workshop_count"] for c in categories)
    return render_template("index.html", categories=categories, total=total)


@bp.route("/health")
def health():
    version = query("SELECT VERSION() AS version", one=True)["version"]
    return jsonify(status="ok", database="connected", mysql_version=version, tables=table_counts())
