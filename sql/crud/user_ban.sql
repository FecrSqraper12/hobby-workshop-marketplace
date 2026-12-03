-- Raw SQL CRUD operations on UserBan (FR-08: ban a user and lift the ban;
-- FR-15: banned accounts cannot log in).
-- Owner: Mehmet Karakuzu
--
-- Run in the MySQL prompt on freshly seeded data:
--   docker exec -it hwm-mysql mysql -u hwm_user -p hobby_workshop
-- The @variables stand for the values the Flask app will pass as %s parameters
-- (@admin_id will be the logged-in admin).
--
-- There is no DELETE: ban rows are never deleted. Lifting a ban is an UPDATE,
-- so the full ban history stays available for the moderation log (Q-06).

-- Demo values: the first admin, and a student and an instructor without an active ban.
SELECT MIN(admin_id) FROM Admin INTO @admin_id;

SELECT st.student_id FROM Student st
WHERE NOT EXISTS (SELECT 1 FROM UserBan b
                  WHERE b.student_id = st.student_id AND b.lifted_at IS NULL)
ORDER BY st.student_id
LIMIT 1
INTO @student_id;

SELECT i.instructor_id FROM Instructor i
WHERE NOT EXISTS (SELECT 1 FROM UserBan b
                  WHERE b.instructor_id = i.instructor_id AND b.lifted_at IS NULL)
ORDER BY i.instructor_id
LIMIT 1
INTO @instructor_id;

-- CREATE: the admin bans a student. The row is inserted only if the student has
-- no active ban, so an account never has two active bans. instructor_id stays
-- NULL (exactly one target, CHECK ck_user_ban_one_target); banned_at defaults to now.
INSERT INTO UserBan (admin_id, student_id, reason)
SELECT @admin_id, @student_id, 'Harassing other participants.'
FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM UserBan
                  WHERE student_id = @student_id AND lifted_at IS NULL);

SET @user_ban_id = LAST_INSERT_ID();

-- CREATE: the same for an instructor account.
INSERT INTO UserBan (admin_id, instructor_id, reason)
SELECT @admin_id, @instructor_id, 'Scamming other users.'
FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM UserBan
                  WHERE instructor_id = @instructor_id AND lifted_at IS NULL);

-- READ: login check (FR-15). Returns 1 if the student has an active ban, in which
-- case the login is refused.
SELECT EXISTS (SELECT 1 FROM UserBan
               WHERE student_id = @student_id AND lifted_at IS NULL) AS is_banned;

-- READ: all active bans with the banned account and the issuing admin, newest
-- first (admin's user ban page).
SELECT b.user_ban_id,
       CASE WHEN b.student_id IS NOT NULL THEN 'Student' ELSE 'Instructor' END AS account_type,
       COALESCE(st.full_name, i.full_name) AS banned_user,
       b.reason, b.banned_at,
       a.full_name AS banned_by
FROM UserBan b
JOIN Admin a           ON a.admin_id = b.admin_id
LEFT JOIN Student st   ON st.student_id = b.student_id
LEFT JOIN Instructor i ON i.instructor_id = b.instructor_id
WHERE b.lifted_at IS NULL
ORDER BY b.banned_at DESC;

-- UPDATE: the admin lifts the student's ban. lifted_at and lifted_by_admin_id are
-- set together (CHECK ck_user_ban_lift_admin). "lifted_at IS NULL" makes sure an
-- already lifted ban is not lifted a second time.
UPDATE UserBan
SET lifted_at = NOW(),
    lifted_by_admin_id = @admin_id
WHERE user_ban_id = @user_ban_id AND lifted_at IS NULL;

-- The ban is still in the table as history, and the student can log in again.
SELECT * FROM UserBan WHERE user_ban_id = @user_ban_id;
SELECT EXISTS (SELECT 1 FROM UserBan
               WHERE student_id = @student_id AND lifted_at IS NULL) AS is_banned;

-- ---------------------------------------------------------------------------
-- Constraint demo: each statement below is EXPECTED TO FAIL.
-- ---------------------------------------------------------------------------

-- CHECK ck_user_ban_one_target: a ban cannot target a student AND an instructor ...
-- ERROR 3819: Check constraint 'ck_user_ban_one_target' is violated.
INSERT INTO UserBan (admin_id, student_id, instructor_id, reason)
VALUES (@admin_id, @student_id, @instructor_id, 'Two targets');

-- ... and it cannot target nobody.
-- ERROR 3819: Check constraint 'ck_user_ban_one_target' is violated.
INSERT INTO UserBan (admin_id, reason) VALUES (@admin_id, 'No target');

-- CHECK ck_user_ban_lift_admin: lifted_at without the lifting admin.
-- ERROR 3819: Check constraint 'ck_user_ban_lift_admin' is violated.
INSERT INTO UserBan (admin_id, student_id, reason, lifted_at)
VALUES (@admin_id, @student_id, 'Lifted by nobody', NOW());

-- CHECK ck_user_ban_lift_order: a ban cannot be lifted before it was issued.
-- ERROR 3819: Check constraint 'ck_user_ban_lift_order' is violated.
INSERT INTO UserBan (admin_id, student_id, reason, banned_at, lifted_at, lifted_by_admin_id)
VALUES (@admin_id, @student_id, 'Wrong dates', '2026-12-01 10:00:00', '2026-11-01 10:00:00', @admin_id);

-- FOREIGN KEY fk_user_ban_student: the banned student must exist.
-- (The key is ON DELETE RESTRICT, so a student with ban history can never be
-- deleted and the history never loses its target.)
-- ERROR 1452: Cannot add or update a child row: a foreign key constraint fails.
INSERT INTO UserBan (admin_id, student_id, reason) VALUES (@admin_id, 999999, 'Unknown student');
