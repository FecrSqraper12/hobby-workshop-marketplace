from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from mysql.connector import IntegrityError

from app.auth_utils import role_required
from app.db import execute, query

bp = Blueprint("instructor", __name__, url_prefix="/instructor")


def _get_owned_workshop(workshop_id):
    workshop = query(
        """
        SELECT w.workshop_id, w.instructor_id, w.title, w.description, w.category_id,
               w.price, w.is_published, w.approval_status, c.name AS category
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


MAX_CAPACITY = 500


def _validate_session_form(form, min_capacity=1, original=None):
    """original: the run being edited (None for a new run)."""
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
    elif start_dt < date.today() and (original is None or start_dt != original["start_date"]):
        errors["start_date"] = "The start date cannot be in the past."

    if not end_raw:
        errors["end_date"] = "Enter an end date."
    elif end_dt is None:
        errors["end_date"] = "Enter a valid end date."
    elif start_dt is not None and end_dt < start_dt:
        errors["end_date"] = "End date must be on or after the start date."
    elif end_dt < date.today() and (original is None or end_dt != original["end_date"]):
        errors["end_date"] = "The end date cannot be in the past."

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
            elif capacity > MAX_CAPACITY:
                errors["capacity"] = f"Capacity can be at most {MAX_CAPACITY}."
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


MAX_PRICE = Decimal("99999999.99")


def _category_options():
    rows = query("SELECT category_id, name FROM Category ORDER BY name")
    return [(r["category_id"], r["name"]) for r in rows]


def _validate_workshop_form(form):
    title = form.get("title", "").strip()
    description = form.get("description", "").strip()
    category_raw = form.get("category_id", "").strip()
    price_raw = form.get("price", "").strip()

    errors = {}
    if not title:
        errors["title"] = "Enter a title."
    elif len(title) > 150:
        errors["title"] = "Use at most 150 characters."

    if len(description) > 2000:
        errors["description"] = "Use at most 2000 characters."

    category_id = int(category_raw) if category_raw.isdigit() else None
    if category_id is None or not query(
        "SELECT 1 FROM Category WHERE category_id = %s", (category_id,), one=True
    ):
        errors["category_id"] = "Choose a category."

    price = None
    try:
        price = Decimal(price_raw)
    except InvalidOperation:
        errors["price"] = "Enter a price, e.g. 750 or 750.50."
    else:
        if not price.is_finite() or price < 0:
            errors["price"] = "Enter a price of 0 or more."
        elif price > MAX_PRICE:
            errors["price"] = "Enter a price below 100,000,000."
        elif price != price.quantize(Decimal("0.01")):
            errors["price"] = "Use at most two decimal places."

    cleaned = {
        "title": title,
        "description": description or None,
        "category_id": category_id,
        "price": price,
    }
    return cleaned, errors


def _render_workshop_form(workshop, form, errors, status=200):
    return render_template(
        "instructor/workshop_form.html",
        workshop=workshop,
        category_options=_category_options(),
        form=form,
        errors=errors,
    ), status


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
    cleaned, errors = _validate_session_form(request.form, min_capacity=min_cap, original=session_obj)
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


@bp.route("/workshops/new", methods=["GET", "POST"])
@role_required("instructor")
def create_workshop():
    if request.method == "GET":
        return _render_workshop_form(None, {}, {})

    cleaned, errors = _validate_workshop_form(request.form)
    if errors:
        return _render_workshop_form(None, request.form, errors, 400)

    execute(
        """
        INSERT INTO Workshop (instructor_id, category_id, title, description, price)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (g.user["id"], cleaned["category_id"], cleaned["title"], cleaned["description"], cleaned["price"]),
    )
    flash("Workshop created. An admin must approve it before you can publish it.", "success")
    return redirect(url_for("instructor.workshops"))


@bp.route("/workshops/<int:workshop_id>/edit", methods=["GET", "POST"])
@role_required("instructor")
def edit_workshop(workshop_id):
    workshop = _get_owned_workshop(workshop_id)

    if request.method == "GET":
        form = {
            "title": workshop["title"],
            "description": workshop["description"] or "",
            "category_id": workshop["category_id"],
            "price": workshop["price"],
        }
        return _render_workshop_form(workshop, form, {})

    cleaned, errors = _validate_workshop_form(request.form)
    if errors:
        return _render_workshop_form(workshop, request.form, errors, 400)

    execute(
        """
        UPDATE Workshop
        SET title = %s, description = %s, category_id = %s, price = %s,
            approval_admin_id = IF(approval_status = 'REJECTED', NULL, approval_admin_id),
            approval_status = IF(approval_status = 'REJECTED', 'PENDING', approval_status)
        WHERE workshop_id = %s AND instructor_id = %s
        """,
        (cleaned["title"], cleaned["description"], cleaned["category_id"], cleaned["price"],
         workshop_id, g.user["id"]),
    )
    if workshop["approval_status"] == "REJECTED":
        flash("Workshop updated and sent back for admin approval.", "success")
    else:
        flash("Workshop updated.", "success")
    return redirect(url_for("instructor.workshops"))


@bp.post("/workshops/<int:workshop_id>/publish")
@role_required("instructor")
def publish_workshop(workshop_id):
    workshop = _get_owned_workshop(workshop_id)
    publish = request.form.get("publish") == "1"

    if publish:
        if g.user.get("approval_status") != "APPROVED":
            flash("An admin must approve your instructor account before you can publish workshops.", "error")
            return redirect(url_for("instructor.workshops"))
        if workshop["approval_status"] != "APPROVED":
            flash("An admin must approve this workshop before you can publish it.", "error")
            return redirect(url_for("instructor.workshops"))

    execute(
        "UPDATE Workshop SET is_published = %s WHERE workshop_id = %s AND instructor_id = %s",
        (publish, workshop_id, g.user["id"]),
    )
    if publish:
        flash(f"'{workshop['title']}' is now published.", "success")
    else:
        flash(f"'{workshop['title']}' is unpublished. Existing enrollments stay.", "info")
    return redirect(url_for("instructor.workshops"))


@bp.post("/workshops/<int:workshop_id>/delete")
@role_required("instructor")
def delete_workshop(workshop_id):
    workshop = _get_owned_workshop(workshop_id)

    if workshop["is_published"]:
        flash("Unpublish the workshop before deleting it.", "error")
        return redirect(url_for("instructor.workshops"))

    has_enrollments = query(
        """
        SELECT 1
        FROM WorkshopSession s
        JOIN EnrollsIn e ON e.session_id = s.session_id
        WHERE s.workshop_id = %s
        LIMIT 1
        """,
        (workshop_id,),
        one=True,
    )
    if has_enrollments:
        flash("This workshop cannot be deleted because students have enrolled in its sessions.", "error")
        return redirect(url_for("instructor.workshops"))

    try:
        execute(
            "DELETE FROM Workshop WHERE workshop_id = %s AND instructor_id = %s AND is_published = FALSE",
            (workshop_id, g.user["id"]),
        )
    except IntegrityError:
        flash("This workshop cannot be deleted because it has moderation records.", "error")
        return redirect(url_for("instructor.workshops"))

    flash(f"'{workshop['title']}' was deleted.", "info")
    return redirect(url_for("instructor.workshops"))
