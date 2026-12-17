"""Admin: ban and unban workshops (#33, FR-09).

These routes are added to the admin blueprint (app/routes/admin.py) in their own module,
like app/routes/admin_user_bans.py, so the admin pages built by different people stay in
separate files.

The SQL follows sql/crud/workshop_ban.sql:
- Ban rows are never deleted. Lifting a ban is an UPDATE that sets lifted_at and
  lifted_by_admin_id together, so the history stays for the moderation log (Q-06).
- A workshop has at most one active ban (INSERT ... WHERE NOT EXISTS).
- A workshop with an active ban disappears from the catalog, search and reviews, because
  those queries already exclude it (NOT EXISTS ... WorkshopBan ... lifted_at IS NULL).
"""
from flask import flash, g, redirect, render_template, request, url_for

from app.auth_utils import role_required
from app.db import execute, query
from app.routes.admin import bp

REASON_MAX_LENGTH = 500  # WorkshopBan.reason is VARCHAR(500)
SEARCH_MAX_LENGTH = 100
CANDIDATE_LIMIT = 100    # options in the workshop list; the search box narrows it down

# All active bans with the workshop, its instructor and the admin who imposed the ban.
ACTIVE_BANS_SQL = """
    SELECT b.workshop_ban_id, w.workshop_id, w.title, i.full_name AS instructor,
           b.reason, b.banned_at, a.full_name AS banned_by,
           TIMESTAMPDIFF(DAY, b.banned_at, NOW()) AS days_active
    FROM WorkshopBan b
    JOIN Workshop w   ON w.workshop_id = b.workshop_id
    JOIN Instructor i ON i.instructor_id = w.instructor_id
    JOIN Admin a      ON a.admin_id = b.admin_id
    WHERE b.lifted_at IS NULL
    ORDER BY b.banned_at DESC, b.workshop_ban_id DESC
"""

# The most recently lifted bans, for context under the active list.
LIFTED_BANS_SQL = """
    SELECT b.workshop_ban_id, w.title, b.reason, b.banned_at, b.lifted_at,
           la.full_name AS lifted_by
    FROM WorkshopBan b
    JOIN Workshop w ON w.workshop_id = b.workshop_id
    JOIN Admin la   ON la.admin_id = b.lifted_by_admin_id
    WHERE b.lifted_at IS NOT NULL
    ORDER BY b.lifted_at DESC, b.workshop_ban_id DESC
    LIMIT 10
"""

# Workshops that can be banned: no active ban. The optional search matches the title or
# the instructor's name. Parameters: search, search, search.
CANDIDATES_SQL = """
    SELECT w.workshop_id, w.title, i.full_name AS instructor, w.approval_status
    FROM Workshop w
    JOIN Instructor i ON i.instructor_id = w.instructor_id
    WHERE NOT EXISTS (SELECT 1 FROM WorkshopBan b
                      WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL)
      AND (%s = '' OR w.title LIKE CONCAT('%%', %s, '%%')
                   OR i.full_name LIKE CONCAT('%%', %s, '%%'))
    ORDER BY w.title, w.workshop_id
    LIMIT {limit}
""".format(limit=CANDIDATE_LIMIT)

# The workshop to ban, with 1 in has_active_ban if it is banned already.
WORKSHOP_SQL = """
    SELECT w.workshop_id, w.title,
           EXISTS (SELECT 1 FROM WorkshopBan b
                   WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL) AS has_active_ban
    FROM Workshop w
    WHERE w.workshop_id = %s
"""

# CREATE: inserted only if the workshop has no active ban; banned_at defaults to now.
BAN_SQL = """
    INSERT INTO WorkshopBan (admin_id, workshop_id, reason)
    SELECT %s, %s, %s
    FROM DUAL
    WHERE NOT EXISTS (SELECT 1 FROM WorkshopBan
                      WHERE workshop_id = %s AND lifted_at IS NULL)
"""

BAN_BY_ID_SQL = """
    SELECT b.workshop_ban_id, b.lifted_at, w.title
    FROM WorkshopBan b
    JOIN Workshop w ON w.workshop_id = b.workshop_id
    WHERE b.workshop_ban_id = %s
"""

# UPDATE: lift the ban. lifted_at and lifted_by_admin_id are set together
# (CHECK ck_workshop_ban_lift_admin); "lifted_at IS NULL" stops a second lift.
LIFT_SQL = """
    UPDATE WorkshopBan
    SET lifted_at = NOW(), lifted_by_admin_id = %s
    WHERE workshop_ban_id = %s AND lifted_at IS NULL
"""

STATUS_LABELS = {"APPROVED": "approved", "PENDING": "pending", "REJECTED": "rejected"}


def _search_term(value):
    return " ".join((value or "").split())[:SEARCH_MAX_LENGTH]


def _render(values=None, errors=None, status=200):
    values = values or {"workshop_id": "", "reason": "", "q": _search_term(request.args.get("q"))}
    search = values["q"]
    candidates = query(CANDIDATES_SQL, (search, search, search))
    options = [
        (c["workshop_id"],
         f"{c['title']} · {c['instructor']} (#{c['workshop_id']}, {STATUS_LABELS.get(c['approval_status'], '')})")
        for c in candidates
    ]
    return render_template(
        "admin/workshop_bans.html",
        active_bans=query(ACTIVE_BANS_SQL),
        lifted_bans=query(LIFTED_BANS_SQL),
        workshop_options=options,
        candidate_limit=CANDIDATE_LIMIT,
        values=values,
        errors=errors or {},
        reason_max=REASON_MAX_LENGTH,
    ), status


def validate_ban(form):
    """Return (values, errors, workshop) for the ban form (NFR-04)."""
    values = {
        "workshop_id": form.get("workshop_id", "").strip(),
        "reason": " ".join(form.get("reason", "").split()),
        "q": _search_term(form.get("q")),
    }
    errors = {}
    workshop = None
    if not values["workshop_id"]:
        errors["workshop_id"] = "Choose the workshop to ban."
    elif not values["workshop_id"].isdigit():
        errors["workshop_id"] = "Choose a workshop from the list."
    else:
        workshop = query(WORKSHOP_SQL, (int(values["workshop_id"]),), one=True)
        if workshop is None:
            errors["workshop_id"] = "This workshop does not exist."
        elif workshop["has_active_ban"]:
            errors["workshop_id"] = f"“{workshop['title']}” is already banned."

    if not values["reason"]:
        errors["reason"] = "Write why the workshop is banned. It is shown in the moderation log."
    elif len(values["reason"]) > REASON_MAX_LENGTH:
        errors["reason"] = f"Use at most {REASON_MAX_LENGTH} characters ({len(values['reason'])} now)."
    return values, errors, workshop


@bp.get("/workshop-bans")
@role_required("admin")
def workshop_bans():
    return _render()


@bp.post("/workshop-bans")
@role_required("admin")
def ban_workshop():
    values, errors, workshop = validate_ban(request.form)
    if errors:
        return _render(values, errors, 400)

    execute(BAN_SQL, (g.user["id"], workshop["workshop_id"], values["reason"], workshop["workshop_id"]))
    flash(f"“{workshop['title']}” is banned and hidden from the catalog and search.", "success")
    return redirect(url_for("admin.workshop_bans"))


@bp.post("/workshop-bans/<int:workshop_ban_id>/lift")
@role_required("admin")
def lift_workshop_ban(workshop_ban_id):
    ban = query(BAN_BY_ID_SQL, (workshop_ban_id,), one=True)
    if ban is None or ban["lifted_at"] is not None:
        flash("This ban is not active any more.", "error")
        return redirect(url_for("admin.workshop_bans"))
    execute(LIFT_SQL, (g.user["id"], workshop_ban_id))
    flash(f"The ban on “{ban['title']}” is lifted. It is visible again if it is approved and published.",
          "success")
    return redirect(url_for("admin.workshop_bans"))
