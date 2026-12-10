from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from mysql.connector import IntegrityError

from app.auth_utils import role_required
from app.db import execute, query

bp = Blueprint("instructor", __name__, url_prefix="/instructor")


def _get_owned_workshop(workshop_id):
    workshop = query(
        """
        SELECT w.workshop_id, w.instructor_id, w.title, w.price, w.is_published,
               w.approval_status, c.name AS category
        FROM Workshop w
        JOIN Category c ON c.category_id = w.category_id
        WHERE w.workshop_id = %s
        """,
        (workshop_id,),
        one=True,
    )
    if workshop is None:
        abort(404)
    if workshop["instructor_id"] != g.user["id"]:
        abort(403)
    return workshop


def _get_workshop_session(workshop_id, session_id):
    session_row = query(
        """
        SELECT s.session_id, s.workshop_id, s.start_date, s.end_date,
               s.schedule, s.venue, s.capacity,
               SUM(CASE WHEN e.status = 'ACTIVE' THEN 1 ELSE 0 END) AS active_enrolled,
               COUNT(e.student_id) AS total_enrollments
        FROM WorkshopSession s
        LEFT JOIN EnrollsIn e ON e.session_id = s.session_id
        WHERE s.session_id = %s AND s.workshop_id = %s
        GROUP BY s.session_id
        """,
        (session_id, workshop_id),
        one=True,
    )
    if session_row is None:
        abort(404)
    session_row["active_enrolled"] = int(session_row["active_enrolled"] or 0)
    session_row["total_enrollments"] = int(session_row["total_enrollments"] or 0)
    return session_row


def _parse_date(raw):
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _validate_session_form(form, min_capacity=1):
    start_raw = form.get("start_date", "").strip()
    end_raw = form.get("end_date", "").strip()
    schedule = form.get("schedule", "").strip()
    venue = form.get("venue", "").strip()
    capacity_raw = form.get("capacity", "").strip()

    errors = {}
    start_dt = _parse_date(start_raw) if start_raw else None
    end_dt = _parse_date(end_raw) if end_raw else None

    if not start_raw:
        errors["start_date"] = "Enter a start date."
    elif start_dt is None:
        errors["start_date"] = "Enter a valid start date."

    if not end_raw:
        errors["end_date"] = "Enter an end date."
    elif end_dt is None:
        errors["end_date"] = "Enter a valid end date."
    elif start_dt is not None and end_dt < start_dt:
        errors["end_date"] = "End date must be on or after the start date."

    if not schedule:
        errors["schedule"] = "Enter the weekly schedule (e.g. Saturdays 10:00–12:00)."
    elif len(schedule) > 100:
        errors["schedule"] = "Use at most 100 characters."

    if not venue:
        errors["venue"] = "Enter the workshop venue."
    elif len(venue) > 200:
        errors["venue"] = "Use at most 200 characters."

    capacity = None
    if not capacity_raw:
        errors["capacity"] = "Enter the seat capacity."
    else:
        try:
            capacity = int(capacity_raw)
        except ValueError:
            errors["capacity"] = "Capacity must be a whole number."
        else:
            if capacity <= 0:
                errors["capacity"] = "Capacity must be at least 1."
            elif capacity < min_capacity:
                errors["capacity"] = f"Capacity cannot be less than {min_capacity} (active enrollments)."

    cleaned = {
        "start_date": start_dt,
        "end_date": end_dt,
        "schedule": schedule,
        "venue": venue,
        "capacity": capacity,
    }
    return cleaned, errors


@bp.get("/workshops")
@role_required("instructor")
def workshops():
    rows = query(
        """
        SELECT w.workshop_id, w.title, w.price, w.is_published, w.approval_status,
               c.name AS category,
               COUNT(s.session_id) AS session_count
        FROM Workshop w
        JOIN Category c ON c.category_id = w.category_id
        LEFT JOIN WorkshopSession s ON s.workshop_id = w.workshop_id
        WHERE w.instructor_id = %s
        GROUP BY w.workshop_id
        ORDER BY w.created_at DESC
        """,
        (g.user["id"],),
    )
    return render_template("instructor/workshops.html", workshops=rows)


@bp.get("/workshops/<int:workshop_id>/sessions")
@role_required("instructor")
def sessions(workshop_id):
    workshop = _get_owned_workshop(workshop_id)
    rows = query(
        """
        SELECT s.session_id, s.start_date, s.end_date, s.schedule, s.venue, s.capacity,
               SUM(CASE WHEN e.status = 'ACTIVE' THEN 1 ELSE 0 END) AS active_enrolled,
               COUNT(e.student_id) AS total_enrollments
        FROM WorkshopSession s
        LEFT JOIN EnrollsIn e ON e.session_id = s.session_id
        WHERE s.workshop_id = %s
        GROUP BY s.session_id
        ORDER BY s.start_date ASC, s.session_id ASC
        """,
        (workshop_id,),
    )
    for r in rows:
        r["active_enrolled"] = int(r["active_enrolled"] or 0)
        r["total_enrollments"] = int(r["total_enrollments"] or 0)
    return render_template("instructor/sessions.html", workshop=workshop, sessions=rows)


@bp.route("/workshops/<int:workshop_id>/sessions/new", methods=["GET", "POST"])
@role_required("instructor")
def create_session(workshop_id):
    workshop = _get_owned_workshop(workshop_id)
    if request.method == "GET":
        return render_template(
            "instructor/session_form.html",
            workshop=workshop,
            session_obj=None,
            form={},
            errors={},
        )

    cleaned, errors = _validate_session_form(request.form)
    if errors:
        return render_template(
            "instructor/session_form.html",
            workshop=workshop,
            session_obj=None,
            form=request.form,
            errors=errors,
        ), 400

    execute(
        """
        INSERT INTO WorkshopSession (workshop_id, start_date, end_date, schedule, venue, capacity)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            workshop_id,
            cleaned["start_date"],
            cleaned["end_date"],
            cleaned["schedule"],
            cleaned["venue"],
            cleaned["capacity"],
        ),
    )
    flash("Session created.", "success")
    return redirect(url_for("instructor.sessions", workshop_id=workshop_id))


@bp.route("/workshops/<int:workshop_id>/sessions/<int:session_id>/edit", methods=["GET", "POST"])
@role_required("instructor")
def edit_session(workshop_id, session_id):
    workshop = _get_owned_workshop(workshop_id)
    session_obj = _get_workshop_session(workshop_id, session_id)

    if request.method == "GET":
        form = {
            "start_date": session_obj["start_date"].isoformat(),
            "end_date": session_obj["end_date"].isoformat(),
            "schedule": session_obj["schedule"],
            "venue": session_obj["venue"],
            "capacity": str(session_obj["capacity"]),
        }
        return render_template(
            "instructor/session_form.html",
            workshop=workshop,
            session_obj=session_obj,
            form=form,
            errors={},
        )

    min_cap = max(1, session_obj["active_enrolled"])
    cleaned, errors = _validate_session_form(request.form, min_capacity=min_cap)
    if errors:
        return render_template(
            "instructor/session_form.html",
            workshop=workshop,
            session_obj=session_obj,
            form=request.form,
            errors=errors,
        ), 400

    execute(
        """
        UPDATE WorkshopSession
        SET start_date = %s, end_date = %s, schedule = %s, venue = %s, capacity = %s
        WHERE session_id = %s AND workshop_id = %s
        """,
        (
            cleaned["start_date"],
            cleaned["end_date"],
            cleaned["schedule"],
            cleaned["venue"],
            cleaned["capacity"],
            session_id,
            workshop_id,
        ),
    )
    flash("Session updated.", "success")
    return redirect(url_for("instructor.sessions", workshop_id=workshop_id))


@bp.post("/workshops/<int:workshop_id>/sessions/<int:session_id>/delete")
@role_required("instructor")
def delete_session(workshop_id, session_id):
    _get_owned_workshop(workshop_id)
    session_obj = _get_workshop_session(workshop_id, session_id)

    if session_obj["total_enrollments"] > 0:
        flash("Cannot delete this session because students have enrollment records for it.", "danger")
        return redirect(url_for("instructor.sessions", workshop_id=workshop_id))

    try:
        execute(
            "DELETE FROM WorkshopSession WHERE session_id = %s AND workshop_id = %s",
            (session_id, workshop_id),
        )
    except IntegrityError:
        flash("Cannot delete this session because it is referenced by existing enrollments.", "danger")
        return redirect(url_for("instructor.sessions", workshop_id=workshop_id))

    flash("Session deleted.", "info")
    return redirect(url_for("instructor.sessions", workshop_id=workshop_id))
