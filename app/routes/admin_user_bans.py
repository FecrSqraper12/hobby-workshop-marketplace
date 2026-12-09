"""Admin: ban and unban student and instructor accounts (FR-08).

These routes are added to the admin blueprint (app/routes/admin.py). They live in their
own module so that the admin pages built by different people stay in separate files.

The SQL follows sql/crud/user_ban.sql:
- Ban rows are never deleted. Lifting a ban is an UPDATE that sets lifted_at and
  lifted_by_admin_id, so the history stays for the moderation log (Q-06).
- An account has at most one active ban (INSERT ... WHERE NOT EXISTS).
- A banned user cannot log in. Their current login stops working on the next request,
  because auth_utils.load_current_user checks for an active ban.
"""
from flask import flash, g, redirect, render_template, request, url_for

from app.auth_utils import role_required
from app.db import execute, query
from app.routes.admin import bp

REASON_MAX_LENGTH = 500  # UserBan.reason is VARCHAR(500)

ACCOUNT_TYPES = {
    "student": {"label": "Student", "table": "Student", "id_col": "student_id"},
    "instructor": {"label": "Instructor", "table": "Instructor", "id_col": "instructor_id"},
}

# All active bans with the banned account and the issuing admin, newest first.
ACTIVE_BANS_SQL = """
    SELECT b.user_ban_id,
           CASE WHEN b.student_id IS NOT NULL THEN 'Student' ELSE 'Instructor' END AS account_type,
           COALESCE(st.full_name, i.full_name) AS banned_user,
           COALESCE(st.email, i.email)         AS email,
           b.reason, b.banned_at,
           a.full_name AS banned_by
    FROM UserBan b
    JOIN Admin a           ON a.admin_id = b.admin_id
    LEFT JOIN Student st   ON st.student_id = b.student_id
    LEFT JOIN Instructor i ON i.instructor_id = b.instructor_id
    WHERE b.lifted_at IS NULL
    ORDER BY b.banned_at DESC, b.user_ban_id DESC
"""

# The most recently lifted bans, for context under the active list.
LIFTED_BANS_SQL = """
    SELECT b.user_ban_id,
           CASE WHEN b.student_id IS NOT NULL THEN 'Student' ELSE 'Instructor' END AS account_type,
           COALESCE(st.full_name, i.full_name) AS banned_user,
           b.reason, b.banned_at, b.lifted_at,
           la.full_name AS lifted_by
    FROM UserBan b
    JOIN Admin la          ON la.admin_id = b.lifted_by_admin_id
    LEFT JOIN Student st   ON st.student_id = b.student_id
    LEFT JOIN Instructor i ON i.instructor_id = b.instructor_id
    WHERE b.lifted_at IS NOT NULL
    ORDER BY b.lifted_at DESC, b.user_ban_id DESC
    LIMIT 10
"""

# The account to ban, with 1 in has_active_ban if it is banned already.
# {table} and {id_col} come from ACCOUNT_TYPES, never from user input.
ACCOUNT_BY_EMAIL_SQL = """
    SELECT x.{id_col} AS id, x.full_name,
           EXISTS (SELECT 1 FROM UserBan b
                   WHERE b.{id_col} = x.{id_col} AND b.lifted_at IS NULL) AS has_active_ban
    FROM {table} x
    WHERE x.email = %s
"""

# CREATE: inserted only if the account has no active ban. Exactly one of student_id and
# instructor_id is set (CHECK ck_user_ban_one_target); banned_at defaults to now.
BAN_SQL = """
    INSERT INTO UserBan (admin_id, {id_col}, reason)
    SELECT %s, %s, %s
    FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM UserBan
                      WHERE {id_col} = %s AND lifted_at IS NULL)
"""

BAN_BY_ID_SQL = """
    SELECT b.user_ban_id, b.lifted_at, COALESCE(st.full_name, i.full_name) AS banned_user
    FROM UserBan b
    LEFT JOIN Student st   ON st.student_id = b.student_id
    LEFT JOIN Instructor i ON i.instructor_id = b.instructor_id
    WHERE b.user_ban_id = %s
"""

# UPDATE: lift the ban. lifted_at and lifted_by_admin_id are set together
# (CHECK ck_user_ban_lift_admin); "lifted_at IS NULL" stops a second lift.
LIFT_SQL = """
    UPDATE UserBan
    SET lifted_at = NOW(), lifted_by_admin_id = %s
    WHERE user_ban_id = %s AND lifted_at IS NULL
"""


def _render(values=None, errors=None, status=200):
    return render_template(
        "admin/user_bans.html",
        active_bans=query(ACTIVE_BANS_SQL),
        lifted_bans=query(LIFTED_BANS_SQL),
        account_types=[(key, t["label"]) for key, t in ACCOUNT_TYPES.items()],
        values=values or {"account_type": "student", "email": "", "reason": ""},
        errors=errors or {},
        reason_max=REASON_MAX_LENGTH,
    ), status


def validate_ban(form):
    """Return (values, errors, account) for the ban form (NFR-04)."""
    values = {
        "account_type": form.get("account_type", ""),
        "email": form.get("email", "").strip().lower(),
        "reason": " ".join(form.get("reason", "").split()),
    }
    errors = {}
    account = None
    meta = ACCOUNT_TYPES.get(values["account_type"])
    if meta is None:
        errors["account_type"] = "Choose student or instructor."
        values["account_type"] = "student"

    if not values["email"]:
        errors["email"] = "Enter the e-mail address of the account."
    elif meta is not None:
        account = query(ACCOUNT_BY_EMAIL_SQL.format(**meta), (values["email"],), one=True)
        if account is None:
            errors["email"] = f"No {meta['label'].lower()} has this e-mail address."
        elif account["has_active_ban"]:
            errors["email"] = f"{account['full_name']} is already banned."

    if not values["reason"]:
        errors["reason"] = "Write why the account is banned. It is shown in the moderation log."
    elif len(values["reason"]) > REASON_MAX_LENGTH:
        errors["reason"] = f"Use at most {REASON_MAX_LENGTH} characters ({len(values['reason'])} now)."
    return values, errors, account


@bp.get("/user-bans")
@role_required("admin")
def user_bans():
    return _render()


@bp.post("/user-bans")
@role_required("admin")
def ban_user():
    values, errors, account = validate_ban(request.form)
    if errors:
        return _render(values, errors, 400)

    meta = ACCOUNT_TYPES[values["account_type"]]
    execute(BAN_SQL.format(id_col=meta["id_col"]),
            (g.user["id"], account["id"], values["reason"], account["id"]))
    flash(f"{account['full_name']} is banned and can no longer log in.", "success")
    return redirect(url_for("admin.user_bans"))


@bp.post("/user-bans/<int:user_ban_id>/lift")
@role_required("admin")
def lift_user_ban(user_ban_id):
    ban = query(BAN_BY_ID_SQL, (user_ban_id,), one=True)
    if ban is None or ban["lifted_at"] is not None:
        flash("This ban is not active any more.", "error")
        return redirect(url_for("admin.user_bans"))
    execute(LIFT_SQL, (g.user["id"], user_ban_id))
    flash(f"The ban on {ban['banned_user']} is lifted. They can log in again.", "success")
    return redirect(url_for("admin.user_bans"))
