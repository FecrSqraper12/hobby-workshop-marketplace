"""Admin: moderation log of all user and workshop bans (#34, FR-08, FR-09).

These routes are added to the admin blueprint (app/routes/admin.py), like
app/routes/admin_user_bans.py, so that each admin page stays in its own file.

The SQL is Q-06 (sql/queries/q06_moderation_log.sql):
- UNION ALL of a UserBan half and a WorkshopBan half with the same columns.
- Admin is joined twice in each half: JOIN for the admin who issued the ban and
  LEFT JOIN for the admin who lifted it (NULL while the ban is active).
- The page only reads. Bans are issued and lifted on the user ban and workshop ban pages.
"""
from flask import render_template, request

from app.auth_utils import role_required
from app.db import query
from app.routes.admin import bp

# Filter buttons: (value, label). The value is checked against these lists before it is
# passed to the SQL as a %s parameter, so an unknown value falls back to "ALL".
STATUS_FILTERS = [("ALL", "All"), ("ACTIVE", "Active"), ("LIFTED", "Lifted")]
TYPE_FILTERS = [("ALL", "All bans"), ("USER", "User bans"), ("WORKSHOP", "Workshop bans")]

# Q-06: one row per ban, active or lifted, newest first. The UNION ALL is wrapped in a
# derived table so that the status and type filters apply to both halves at once.
# Parameters: status, status, ban type, ban type ('ALL' turns a filter off).
MODERATION_LOG_SQL = """
    SELECT log.*
    FROM (
        SELECT 'USER'                                         AS ban_type,
               ub.user_ban_id                                 AS ban_id,
               CASE WHEN ub.student_id IS NOT NULL THEN 'Student'
                    ELSE 'Instructor' END                     AS target_type,
               COALESCE(st.full_name, i.full_name)            AS target_name,
               ub.reason,
               ub.banned_at,
               ia.full_name                                   AS banned_by,
               ub.lifted_at,
               la.full_name                                   AS lifted_by,
               CASE WHEN ub.lifted_at IS NULL THEN 'ACTIVE'
                    ELSE 'LIFTED' END                         AS status,
               TIMESTAMPDIFF(DAY, ub.banned_at, COALESCE(ub.lifted_at, NOW())) AS days_banned
        FROM UserBan ub
        JOIN Admin ia          ON ia.admin_id = ub.admin_id
        LEFT JOIN Admin la     ON la.admin_id = ub.lifted_by_admin_id
        LEFT JOIN Student st   ON st.student_id = ub.student_id
        LEFT JOIN Instructor i ON i.instructor_id = ub.instructor_id

        UNION ALL

        SELECT 'WORKSHOP',
               wb.workshop_ban_id,
               'Workshop',
               w.title,
               wb.reason,
               wb.banned_at,
               ia.full_name,
               wb.lifted_at,
               la.full_name,
               CASE WHEN wb.lifted_at IS NULL THEN 'ACTIVE' ELSE 'LIFTED' END,
               TIMESTAMPDIFF(DAY, wb.banned_at, COALESCE(wb.lifted_at, NOW()))
        FROM WorkshopBan wb
        JOIN Workshop w        ON w.workshop_id = wb.workshop_id
        JOIN Admin ia          ON ia.admin_id = wb.admin_id
        LEFT JOIN Admin la     ON la.admin_id = wb.lifted_by_admin_id
    ) AS log
    WHERE (%s = 'ALL' OR log.status = %s)
      AND (%s = 'ALL' OR log.ban_type = %s)
    ORDER BY log.banned_at DESC, log.ban_type, log.ban_id
"""

# Totals for the summary strip, over both ban tables and independent of the filters.
TOTALS_SQL = """
    SELECT
        (SELECT COUNT(*) FROM UserBan)                            AS user_bans,
        (SELECT COUNT(*) FROM WorkshopBan)                        AS workshop_bans,
        (SELECT COUNT(*) FROM UserBan WHERE lifted_at IS NULL)
      + (SELECT COUNT(*) FROM WorkshopBan WHERE lifted_at IS NULL) AS active_bans
"""

# Q-06 summary: bans issued and lifted per admin. Correlated COUNT subqueries, so admins
# with no moderation activity are listed with zeros.
ADMIN_SUMMARY_SQL = """
    SELECT a.admin_id,
           a.full_name,
           (SELECT COUNT(*) FROM UserBan ub WHERE ub.admin_id = a.admin_id)
         + (SELECT COUNT(*) FROM WorkshopBan wb WHERE wb.admin_id = a.admin_id)          AS bans_issued,
           (SELECT COUNT(*) FROM UserBan ub WHERE ub.lifted_by_admin_id = a.admin_id)
         + (SELECT COUNT(*) FROM WorkshopBan wb WHERE wb.lifted_by_admin_id = a.admin_id) AS bans_lifted
    FROM Admin a
    ORDER BY bans_issued DESC, a.full_name
"""


def _choice(name, options):
    """The ?name= value if it is one of the options, otherwise 'ALL'."""
    value = request.args.get(name, "ALL").upper()
    return value if value in {key for key, _ in options} else "ALL"


@bp.get("/moderation-log")
@role_required("admin")
def moderation_log():
    status = _choice("status", STATUS_FILTERS)
    ban_type = _choice("type", TYPE_FILTERS)
    return render_template(
        "admin/moderation_log.html",
        entries=query(MODERATION_LOG_SQL, (status, status, ban_type, ban_type)),
        totals=query(TOTALS_SQL, one=True),
        admin_summary=query(ADMIN_SUMMARY_SQL),
        status=status,
        ban_type=ban_type,
        status_filters=STATUS_FILTERS,
        type_filters=TYPE_FILTERS,
    )
