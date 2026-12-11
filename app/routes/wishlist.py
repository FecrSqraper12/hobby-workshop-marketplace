from flask import flash, g, redirect, render_template, request, url_for
from mysql.connector import IntegrityError

from app.db import execute, query
from app.routes.main import VISIBLE_WORKSHOP_SQL, WORKSHOP_REVIEW_SUMMARY_SQL
from app.routes.student import bp

OPEN_RUN_SQL = """
    SELECT 1
    FROM WorkshopSession s
    WHERE s.workshop_id = w.workshop_id
      AND s.end_date >= CURRENT_DATE
      AND s.capacity > (SELECT COUNT(*) FROM EnrollsIn e
                        WHERE e.session_id = s.session_id AND e.status = 'ACTIVE')
"""

# Q-04 (sql/queries/q04_wishlist_open_runs.sql) with the card columns of Q-01. With
# only_open = 1 it keeps only the workshops that have an open run with free seats.
WISHLIST_SQL = f"""
    SELECT w.workshop_id,
           w.title,
           c.name AS category,
           i.full_name AS instructor,
           w.price,
           wl.added_at,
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
           {WORKSHOP_REVIEW_SUMMARY_SQL}
    FROM Wishlists wl
    JOIN Workshop w ON w.workshop_id = wl.workshop_id
    JOIN Category c ON c.category_id = w.category_id
    JOIN Instructor i ON i.instructor_id = w.instructor_id
    WHERE wl.student_id = %s
      AND {VISIBLE_WORKSHOP_SQL}
      AND (%s = 0 OR EXISTS ({OPEN_RUN_SQL}))
    ORDER BY wl.added_at DESC
"""


def _back(default):
    target = request.form.get("next", "")
    if target.startswith("/") and not target.startswith("//"):
        return redirect(target)
    return redirect(default)


@bp.get("/wishlist")
def wishlist():
    only_open = request.args.get("open") == "1"
    rows = query(WISHLIST_SQL, (g.user["id"], int(only_open)))
    return render_template("student/wishlist.html", rows=rows, only_open=only_open)


@bp.post("/wishlist/<int:workshop_id>")
def wishlist_add(workshop_id):
    workshop = query(
        f"SELECT w.title FROM Workshop w WHERE w.workshop_id = %s AND {VISIBLE_WORKSHOP_SQL}",
        (workshop_id,),
        one=True,
    )
    if workshop is None:
        flash("This workshop is not available.", "error")
        return _back(url_for("student.wishlist"))
    try:
        execute(
            "INSERT INTO Wishlists (student_id, workshop_id) VALUES (%s, %s)",
            (g.user["id"], workshop_id),
        )
    except IntegrityError:
        pass
    flash(f"'{workshop['title']}' was added to your wishlist.", "success")
    return _back(url_for("main.workshop_detail", workshop_id=workshop_id))


@bp.post("/wishlist/<int:workshop_id>/remove")
def wishlist_remove(workshop_id):
    execute(
        "DELETE FROM Wishlists WHERE student_id = %s AND workshop_id = %s",
        (g.user["id"], workshop_id),
    )
    flash("Removed from your wishlist.", "info")
    return _back(url_for("student.wishlist"))
