-- Q-06: Moderation log of all user and workshop bans, with the admins who
-- issued and lifted them (FR-08, FR-09; history requirement DR-14).
-- Owner: Ahmet Emin Kaya
--
-- Returns one row per ban, active or lifted, newest first:
--   ban_type     'USER' or 'WORKSHOP'
--   target_type  'Student', 'Instructor' or 'Workshop'
--   target_name  the banned person's name or the banned workshop's title
--   reason, banned_at, banned_by (issuing admin)
--   lifted_at, lifted_by         (NULL while the ban is still active)
--   status       'ACTIVE' or 'LIFTED'
--   days_banned  days from the ban until it was lifted (or until now if active)
--
-- Techniques:
--   * UNION ALL of a UserBan query and a WorkshopBan query with the same
--     column list, so both kinds of ban appear in one log. UNION ALL (not
--     UNION) because the two halves can never contain the same row, so the
--     duplicate check of UNION would only cost time.
--   * Admin is joined twice in each half: an inner JOIN for the issuing admin
--     (admin_id is NOT NULL) and a LEFT JOIN for the lifting admin
--     (lifted_by_admin_id is NULL while the ban is active).
--   * In the UserBan half, LEFT JOINs to Student and Instructor resolve the
--     target's name; exactly one of them matches (CHECK ck_user_ban_one_target),
--     and COALESCE picks it.
--   * CASE for the status, TIMESTAMPDIFF for the ban duration.
--
-- Parameter (%s in Flask): @only_active = TRUE shows only bans that are still
-- active; FALSE shows the full history.

SET @only_active = FALSE;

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
WHERE (@only_active = FALSE OR ub.lifted_at IS NULL)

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
WHERE (@only_active = FALSE OR wb.lifted_at IS NULL)

ORDER BY banned_at DESC, ban_type, ban_id;

-- Summary for the moderation page: how many bans each admin has issued and
-- lifted, over both ban tables. Correlated subqueries with COUNT, so admins
-- with no moderation activity are listed with zeros.
SELECT a.admin_id,
       a.full_name,
       (SELECT COUNT(*) FROM UserBan ub WHERE ub.admin_id = a.admin_id)
     + (SELECT COUNT(*) FROM WorkshopBan wb WHERE wb.admin_id = a.admin_id)          AS bans_issued,
       (SELECT COUNT(*) FROM UserBan ub WHERE ub.lifted_by_admin_id = a.admin_id)
     + (SELECT COUNT(*) FROM WorkshopBan wb WHERE wb.lifted_by_admin_id = a.admin_id) AS bans_lifted
FROM Admin a
ORDER BY bans_issued DESC, a.full_name;
