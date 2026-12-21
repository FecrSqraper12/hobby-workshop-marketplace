from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.auth_utils import role_required
from app.db import execute, query

bp = Blueprint("admin", __name__, url_prefix="/admin")

VALID_STATUSES = ("PENDING", "APPROVED", "REJECTED", "ALL")
VALID_DECISIONS = {"APPROVED", "REJECTED"}


def _status_filter():
    status = request.args.get("status", "PENDING").upper()
    return status if status in VALID_STATUSES else "PENDING"


@bp.get("/")
@role_required("admin")
def index():
    return redirect(url_for("admin.approvals"))


@bp.get("/approvals")
@role_required("admin")
def approvals():
    status = _status_filter()

    if status == "ALL":
        instructors = query(
            """
            SELECT i.instructor_id, i.full_name, i.email, i.is_verified,
                   i.registered_at, i.approval_status,
                   a.full_name AS reviewed_by
            FROM Instructor i
            LEFT JOIN Admin a ON a.admin_id = i.approval_admin_id
            ORDER BY (i.approval_status = 'PENDING') DESC, i.registered_at DESC
            """
        )
        workshops = query(
            """
            SELECT w.workshop_id, w.title, w.description, w.price,
                   w.is_published, w.approval_status, w.created_at,
                   c.name AS category,
                   i.full_name AS instructor_name,
                   i.approval_status AS instructor_status,
                   a.full_name AS reviewed_by
            FROM Workshop w
            JOIN Category c ON c.category_id = w.category_id
            JOIN Instructor i ON i.instructor_id = w.instructor_id
            LEFT JOIN Admin a ON a.admin_id = w.approval_admin_id
            ORDER BY (w.approval_status = 'PENDING') DESC, w.created_at DESC
            """
        )
    else:
        instructors = query(
            """
            SELECT i.instructor_id, i.full_name, i.email, i.is_verified,
                   i.registered_at, i.approval_status,
                   a.full_name AS reviewed_by
            FROM Instructor i
            LEFT JOIN Admin a ON a.admin_id = i.approval_admin_id
            WHERE i.approval_status = %s
            ORDER BY i.registered_at DESC
            """,
            (status,),
        )
        workshops = query(
            """
            SELECT w.workshop_id, w.title, w.description, w.price,
                   w.is_published, w.approval_status, w.created_at,
                   c.name AS category,
                   i.full_name AS instructor_name,
                   i.approval_status AS instructor_status,
                   a.full_name AS reviewed_by
            FROM Workshop w
            JOIN Category c ON c.category_id = w.category_id
            JOIN Instructor i ON i.instructor_id = w.instructor_id
            LEFT JOIN Admin a ON a.admin_id = w.approval_admin_id
            WHERE w.approval_status = %s
            ORDER BY w.created_at DESC
            """,
            (status,),
        )

    pending_counts = query(
        """
        SELECT
            (SELECT COUNT(*) FROM Instructor WHERE approval_status = 'PENDING') AS pending_instructors,
            (SELECT COUNT(*) FROM Workshop WHERE approval_status = 'PENDING') AS pending_workshops
        """,
        one=True,
    )

    return render_template(
        "admin/approvals.html",
        status=status,
        instructors=instructors,
        workshops=workshops,
        pending_instructors=pending_counts["pending_instructors"],
        pending_workshops=pending_counts["pending_workshops"],
    )


@bp.post("/instructors/<int:instructor_id>/decision")
@role_required("admin")
def decide_instructor(instructor_id):
    decision = request.form.get("decision", "").upper()
    if decision not in VALID_DECISIONS:
        abort(400)

    instructor = query(
        "SELECT instructor_id, full_name FROM Instructor WHERE instructor_id = %s",
        (instructor_id,),
        one=True,
    )
    if instructor is None:
        abort(404)

    execute(
        """
        UPDATE Instructor
        SET approval_status = %s, approval_admin_id = %s
        WHERE instructor_id = %s
        """,
        (decision, g.user["id"], instructor_id),
    )

    verb = "approved" if decision == "APPROVED" else "rejected"
    tone = "success" if decision == "APPROVED" else "info"
    flash(f"Instructor {instructor['full_name']} has been {verb}.", tone)
    return redirect(url_for("admin.approvals", status=_status_filter()))


@bp.post("/workshops/<int:workshop_id>/decision")
@role_required("admin")
def decide_workshop(workshop_id):
    decision = request.form.get("decision", "").upper()
    if decision not in VALID_DECISIONS:
        abort(400)

    workshop = query(
        """
        SELECT w.workshop_id, w.title, i.full_name AS instructor_name,
               i.approval_status AS instructor_status
        FROM Workshop w
        JOIN Instructor i ON i.instructor_id = w.instructor_id
        WHERE w.workshop_id = %s
        """,
        (workshop_id,),
        one=True,
    )
    if workshop is None:
        abort(404)

    if decision == "APPROVED" and workshop["instructor_status"] != "APPROVED":
        flash(f"Approve the instructor {workshop['instructor_name']} first; "
              f"only workshops of approved instructors can be approved.", "error")
        return redirect(url_for("admin.approvals", status=_status_filter()))

    if decision == "REJECTED":
        execute(
            """
            UPDATE Workshop
            SET approval_status = 'REJECTED', approval_admin_id = %s, is_published = FALSE
            WHERE workshop_id = %s
            """,
            (g.user["id"], workshop_id),
        )
    else:
        execute(
            """
            UPDATE Workshop
            SET approval_status = 'APPROVED', approval_admin_id = %s
            WHERE workshop_id = %s
            """,
            (g.user["id"], workshop_id),
        )

    verb = "approved" if decision == "APPROVED" else "rejected"
    tone = "success" if decision == "APPROVED" else "info"
    flash(f"Workshop '{workshop['title']}' has been {verb}.", tone)
    return redirect(url_for("admin.approvals", status=_status_filter()))
