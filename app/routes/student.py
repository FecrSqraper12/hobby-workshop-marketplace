import re
from hmac import compare_digest
from secrets import token_urlsafe

from flask import (
    Blueprint, abort, flash, g, make_response, redirect, render_template, request, session, url_for,
)
from mysql.connector import IntegrityError

from app.auth_utils import JWT_COOKIE_NAME, check_password, role_required
from app.db import query, transaction
from app.routes.main import VISIBLE_WORKSHOP_SQL

bp = Blueprint("student", __name__)

PAYMENT_METHODS = {
    "CREDIT_CARD": "Credit card",
    "DEBIT_CARD": "Debit card",
    "BANK_TRANSFER": "Bank transfer",
}

HISTORY_SQL = """
    SELECT e.session_id, w.title, s.start_date, s.end_date, e.enrolled_at, e.amount_paid,
           e.payment_method, e.status, e.dropped_at,
           (e.status = 'ACTIVE' AND s.end_date >= CURRENT_DATE) AS can_drop
    FROM EnrollsIn e
    JOIN WorkshopSession s ON s.session_id = e.session_id
    JOIN Workshop w ON w.workshop_id = s.workshop_id
    WHERE e.student_id = %s
    ORDER BY s.start_date DESC, e.session_id DESC
"""

ENROLLMENT_SESSION_SQL = f"""
    SELECT w.workshop_id, w.title, w.price, s.start_date, s.end_date, s.capacity,
           (s.end_date >= CURRENT_DATE) AS is_open,
           (existing.student_id IS NOT NULL) AS already_enrolled,
           (SELECT COUNT(*) FROM EnrollsIn e
            WHERE e.session_id = s.session_id AND e.status = 'ACTIVE') AS active_count
    FROM WorkshopSession s
    JOIN Workshop w ON w.workshop_id = s.workshop_id
    LEFT JOIN EnrollsIn existing ON existing.session_id = s.session_id AND existing.student_id = %s
    WHERE s.session_id = %s AND {VISIBLE_WORKSHOP_SQL}
"""

# Q-05 (sql/queries/q05_not_reviewed.sql): the workshops the student enrolled in (active or
# dropped) but has not reviewed yet, limited to runs that have started (when reviewing is
# allowed) and to workshops students can still see. Shown on My enrollments as a prompt.
NOT_REVIEWED_SQL = f"""
    SELECT DISTINCT w.workshop_id, w.title
    FROM EnrollsIn e
    JOIN WorkshopSession s ON s.session_id = e.session_id
    JOIN Workshop w        ON w.workshop_id = s.workshop_id
    WHERE e.student_id = %s
      AND s.start_date <= CURRENT_DATE
      AND {VISIBLE_WORKSHOP_SQL}
      AND NOT EXISTS (SELECT 1 FROM Reviews r
                      WHERE r.student_id = e.student_id AND r.workshop_id = s.workshop_id)
    ORDER BY w.title
"""

# DELETE: a student removes their own account only without enrollment or ban history.
# Reviews and wishlist entries are deleted with the account (ON DELETE CASCADE).
DELETE_ACCOUNT_SQL = """
    DELETE FROM Student
    WHERE student_id = %s
      AND NOT EXISTS (SELECT 1 FROM EnrollsIn e WHERE e.student_id = Student.student_id)
      AND NOT EXISTS (SELECT 1 FROM UserBan b WHERE b.student_id = Student.student_id)
"""

LOCK_SESSION_SQL = "SELECT session_id FROM WorkshopSession WHERE session_id = %s FOR UPDATE"

INSERT_ENROLLMENT_SQL = """
    INSERT INTO EnrollsIn (student_id, session_id, amount_paid, payment_method, status)
    VALUES (%s, %s, %s, %s, 'ACTIVE')
"""

DROP_ENROLLMENT_SQL = """
    UPDATE EnrollsIn e
    JOIN WorkshopSession s ON s.session_id = e.session_id
    SET e.status = 'DROPPED', e.dropped_at = NOW()
    WHERE e.student_id = %s AND e.session_id = %s
      AND e.status = 'ACTIVE' AND s.end_date >= CURRENT_DATE
"""


@bp.before_request
@role_required("student")
def require_verified_student():
    student = query("SELECT is_verified FROM Student WHERE student_id = %s", (g.user["id"],), one=True)
    if not student or not student["is_verified"]:
        abort(403)


def session_key(value):
    if not re.fullmatch(r"[1-9][0-9]{0,9}", value):
        abort(404)
    return int(value)


def csrf_token():
    if session.get("enrollment_csrf_student") != g.user["id"] or "enrollment_csrf" not in session:
        session["enrollment_csrf_student"] = g.user["id"]
        session["enrollment_csrf"] = token_urlsafe(32)
    return session["enrollment_csrf"]


def require_csrf():
    expected = session.get("enrollment_csrf")
    supplied = request.form.get("csrf_token", "")
    if (session.get("enrollment_csrf_student") != g.user["id"] or not expected
            or not compare_digest(expected.encode(), supplied.encode())):
        abort(400, "Invalid form token. Reload the page and try again.")


def require_available(offer):
    if offer is None:
        abort(404)
    if not offer["is_open"]:
        abort(409, "This session has ended.")
    if offer["already_enrolled"]:
        abort(409, "You already have a record for this session.")
    if offer["active_count"] >= offer["capacity"]:
        abort(409, "This session is full.")


@bp.get("/enrollments")
def enrollments():
    rows = query(HISTORY_SQL, (g.user["id"],))
    to_review = query(NOT_REVIEWED_SQL, (g.user["id"],))
    return render_template(
        "student/enrollments.html", rows=rows, to_review=to_review,
        payment_methods=PAYMENT_METHODS, csrf_token=csrf_token(), delete_error=None
    )


@bp.post("/account/delete")
def delete_account():
    require_csrf()
    student_id = g.user["id"]
    error = None
    try:
        with transaction() as cur:
            cur.execute("SELECT password_hash FROM Student WHERE student_id = %s FOR UPDATE", (student_id,))
            account = cur.fetchone()
            if account is None:
                error = "This account is no longer available."
            elif not check_password(account["password_hash"], request.form.get("password", "")):
                error = "The password is not correct."
            else:
                cur.execute("SELECT 1 FROM EnrollsIn WHERE student_id = %s LIMIT 1", (student_id,))
                if cur.fetchone():
                    error = "Accounts with enrollment history cannot be deleted."
                else:
                    cur.execute("SELECT 1 FROM UserBan WHERE student_id = %s LIMIT 1", (student_id,))
                    if cur.fetchone():
                        error = "Accounts with ban history cannot be deleted."
                    else:
                        cur.execute(DELETE_ACCOUNT_SQL, (student_id,))
                        if cur.rowcount != 1:
                            error = "The account was not deleted. Please try again."
    except IntegrityError:
        error = "The account could not be deleted because related records exist."
    if error:
        return render_template(
            "student/enrollments.html", rows=query(HISTORY_SQL, (student_id,)),
            to_review=query(NOT_REVIEWED_SQL, (student_id,)), payment_methods=PAYMENT_METHODS,
            csrf_token=csrf_token(), delete_error=error,
        ), 400
    response = make_response(redirect(url_for("main.index")))
    response.delete_cookie(JWT_COOKIE_NAME)
    session.clear()
    flash("Your account was deleted.", "info")
    return response


@bp.route("/enroll/<session_id>", methods=["GET", "POST"])
def enroll(session_id):
    session_id = session_key(session_id)
    student_id = g.user["id"]
    params = (student_id, session_id)
    method = None
    errors = {}
    if request.method == "POST":
        require_csrf()
        method = request.form.get("payment_method")
        if method not in PAYMENT_METHODS:
            errors["payment_method"] = "Choose a valid payment method."
        else:
            with transaction() as cur:
                cur.execute(LOCK_SESSION_SQL, (session_id,))
                if cur.fetchone() is None:
                    abort(404)
                cur.execute(ENROLLMENT_SESSION_SQL + " FOR UPDATE OF w", params)
                offer = cur.fetchone()
                require_available(offer)
                cur.execute(INSERT_ENROLLMENT_SQL, (student_id, session_id, offer["price"], method))
            flash("You are enrolled.", "success")
            return redirect(url_for("student.enrollments"), code=303)

    offer = query(ENROLLMENT_SESSION_SQL, params, one=True)
    require_available(offer)
    return render_template(
        "student/enroll.html", offer=offer, session_id=session_id, payment_methods=PAYMENT_METHODS.items(),
        csrf_token=csrf_token(), method=method, errors=errors,
    ), 400 if errors else 200


@bp.post("/enrollments/<session_id>/drop")
def drop_enrollment(session_id):
    session_id = session_key(session_id)
    require_csrf()
    with transaction() as cur:
        cur.execute(LOCK_SESSION_SQL, (session_id,))
        if cur.fetchone() is None:
            abort(404)
        cur.execute(DROP_ENROLLMENT_SQL, (g.user["id"], session_id))
        if cur.rowcount != 1:
            abort(409, "This enrollment cannot be dropped.")
    flash("You dropped out of the session.", "success")
    return redirect(url_for("student.enrollments"), code=303)
