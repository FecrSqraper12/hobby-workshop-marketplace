"""Students write, edit and delete their own review of a workshop (FR-07).

The SQL follows sql/crud/reviews.sql:
- A student may review a workshop once they have an enrollment (active or dropped) in one
  of its sessions that has already started.
- There is one review per student and workshop (primary key student_id, workshop_id).
- Students change or delete only their own review.
"""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from mysql.connector import IntegrityError

from app.auth_utils import role_required
from app.db import execute, query

bp = Blueprint("reviews", __name__, url_prefix="/workshops/<int:workshop_id>/review")

COMMENT_MAX_LENGTH = 2000

# The workshop, if students can see it (same rule as VISIBLE_WORKSHOP_SQL in main.py).
VISIBLE_WORKSHOP_SQL = """
    SELECT w.workshop_id, w.title, c.name AS category
    FROM Workshop w
    JOIN Category c ON c.category_id = w.category_id
    WHERE w.workshop_id = %s
      AND w.approval_status = 'APPROVED'
      AND w.is_published = TRUE
      AND NOT EXISTS (SELECT 1 FROM WorkshopBan b
                      WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL)
      AND EXISTS (SELECT 1 FROM Instructor vi
                  WHERE vi.instructor_id = w.instructor_id AND vi.approval_status = 'APPROVED')
      AND NOT EXISTS (SELECT 1 FROM UserBan ub
                      WHERE ub.instructor_id = w.instructor_id AND ub.lifted_at IS NULL)
"""

# 1 if the student has an enrollment (active or dropped) in a session of the workshop
# that has already started, so only students who could attend can review.
HAS_ENROLLMENT_SQL = """
    SELECT EXISTS (SELECT 1
                   FROM EnrollsIn e
                   JOIN WorkshopSession s ON s.session_id = e.session_id
                   WHERE e.student_id = %s AND s.workshop_id = %s
                     AND s.start_date <= CURRENT_DATE) AS enrolled
"""

OWN_REVIEW_SQL = """
    SELECT r.student_id, r.workshop_id, st.full_name, r.rating, r.comment, r.reviewed_at
    FROM Reviews r
    JOIN Student st ON st.student_id = r.student_id
    WHERE r.student_id = %s AND r.workshop_id = %s
"""

# CREATE: inserted only if the student has an enrollment in one of the workshop's sessions
# that has already started.
INSERT_REVIEW_SQL = """
    INSERT INTO Reviews (student_id, workshop_id, rating, comment)
    SELECT %s, %s, %s, %s
    FROM DUAL
    WHERE EXISTS (SELECT 1
                  FROM EnrollsIn e
                  JOIN WorkshopSession s ON s.session_id = e.session_id
                  WHERE e.student_id = %s AND s.workshop_id = %s
                    AND s.start_date <= CURRENT_DATE)
"""

# UPDATE: the full primary key in WHERE changes only this student's review.
UPDATE_REVIEW_SQL = """
    UPDATE Reviews
    SET rating = %s, comment = %s, reviewed_at = NOW()
    WHERE student_id = %s AND workshop_id = %s
"""

DELETE_REVIEW_SQL = """
    DELETE FROM Reviews
    WHERE student_id = %s AND workshop_id = %s
"""

RATING_CHOICES = [
    ("5", "5 · Excellent"),
    ("4", "4 · Good"),
    ("3", "3 · Okay"),
    ("2", "2 · Poor"),
    ("1", "1 · Bad"),
]


def review_state(workshop_id):
    """What the signed-in user may do with reviews on a workshop's detail page.

    Returns {"is_student", "can_write", "own"}: can_write is True for an enrolled
    student without a review; own is the student's existing review or None.
    """
    user = g.get("user")
    if not user or user["role"] != "student":
        return {"is_student": False, "can_write": False, "own": None}
    own = query(OWN_REVIEW_SQL, (user["id"], workshop_id), one=True)
    enrolled = query(HAS_ENROLLMENT_SQL, (user["id"], workshop_id), one=True)["enrolled"]
    return {"is_student": True, "can_write": bool(enrolled) and own is None, "own": own}


def validate_review(form):
    """Return (values, errors) for the review form (NFR-04)."""
    errors = {}
    rating_raw = form.get("rating", "").strip()
    comment = form.get("comment", "").strip()
    if rating_raw not in {value for value, _ in RATING_CHOICES}:
        errors["rating"] = "Choose a rating from 1 to 5."
    if len(comment) > COMMENT_MAX_LENGTH:
        errors["comment"] = f"Use at most {COMMENT_MAX_LENGTH} characters ({len(comment)} now)."
    values = {"rating": rating_raw, "comment": comment}
    return values, errors


def _detail_url(workshop_id):
    return url_for("main.workshop_detail", workshop_id=workshop_id) + "#reviews"


def _load_workshop_or_404(workshop_id):
    workshop = query(VISIBLE_WORKSHOP_SQL, (workshop_id,), one=True)
    if workshop is None:
        abort(404)
    return workshop


@bp.route("", methods=["GET", "POST"])
@role_required("student")
def form(workshop_id):
    workshop = _load_workshop_or_404(workshop_id)
    student_id = g.user["id"]
    own = query(OWN_REVIEW_SQL, (student_id, workshop_id), one=True)

    if own is None:
        enrolled = query(HAS_ENROLLMENT_SQL, (student_id, workshop_id), one=True)["enrolled"]
        if not enrolled:
            flash("You can review a workshop once a session you enrolled in has started.", "error")
            return redirect(_detail_url(workshop_id))

    if request.method == "GET":
        values = {"rating": str(own["rating"]) if own else "",
                  "comment": (own["comment"] or "") if own else ""}
        return render_template("reviews/form.html", workshop=workshop, own=own,
                               values=values, errors={}, ratings=RATING_CHOICES)

    values, errors = validate_review(request.form)
    if errors:
        return render_template("reviews/form.html", workshop=workshop, own=own,
                               values=values, errors=errors, ratings=RATING_CHOICES), 400

    comment = values["comment"] or None
    if own:
        execute(UPDATE_REVIEW_SQL, (int(values["rating"]), comment, student_id, workshop_id))
        flash("Your review was updated.", "success")
    else:
        try:
            execute(INSERT_REVIEW_SQL,
                    (student_id, workshop_id, int(values["rating"]), comment, student_id, workshop_id))
        except IntegrityError:
            # The form was sent twice: the primary key allows one review per workshop.
            flash("You have already reviewed this workshop. You can edit your review.", "error")
            return redirect(_detail_url(workshop_id))
        flash("Thanks, your review is posted.", "success")
    return redirect(_detail_url(workshop_id))


@bp.post("/delete")
@role_required("student")
def delete(workshop_id):
    _load_workshop_or_404(workshop_id)
    if query(OWN_REVIEW_SQL, (g.user["id"], workshop_id), one=True) is None:
        flash("You have no review of this workshop to delete.", "error")
        return redirect(_detail_url(workshop_id))
    execute(DELETE_REVIEW_SQL, (g.user["id"], workshop_id))
    flash("Your review was deleted.", "success")
    return redirect(_detail_url(workshop_id))
