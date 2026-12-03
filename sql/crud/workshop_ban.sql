-- Raw SQL CRUD operations on WorkshopBan (FR-09: an admin bans an inappropriate
-- workshop and can lift the ban later; FR-05 / FR-12: a workshop with an active
-- ban is hidden from the catalog and search).
-- Owner: Ahmet Emin Kaya
--
-- Run in the MySQL prompt on freshly seeded data:
--   docker exec -it hwm-mysql mysql -u hwm_user -p hobby_workshop
-- The @variables stand for the values the Flask app will pass as %s parameters
-- (@admin_id will be the logged-in admin).
--
-- There is no DELETE: ban rows are never deleted. Lifting a ban is an UPDATE,
-- so the full ban history stays available for the moderation log (Q-06).
-- A ban is "active" while lifted_at IS NULL.

-- Demo values: the admin who imposes the ban, a different admin who lifts it,
-- and an approved workshop that has no active ban.
SELECT MIN(admin_id) FROM Admin INTO @admin_id;
SELECT MAX(admin_id) FROM Admin INTO @lifting_admin_id;

SELECT w.workshop_id FROM Workshop w
WHERE w.approval_status = 'APPROVED'
  AND NOT EXISTS (SELECT 1 FROM WorkshopBan b
                  WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL)
ORDER BY w.workshop_id
LIMIT 1
INTO @workshop_id;

-- CREATE: the admin bans the workshop. The row is inserted only if the workshop
-- has no active ban, so a workshop never has two active bans at the same time.
-- banned_at defaults to the current time; lifted_at and lifted_by_admin_id stay NULL.
INSERT INTO WorkshopBan (admin_id, workshop_id, reason)
SELECT @admin_id, @workshop_id, 'Misleading workshop content.'
FROM DUAL
WHERE NOT EXISTS (SELECT 1 FROM WorkshopBan
                  WHERE workshop_id = @workshop_id AND lifted_at IS NULL);

SET @workshop_ban_id = LAST_INSERT_ID();

-- READ: visibility check used by the catalog and search (FR-05, FR-12).
-- Returns 1 while the workshop has an active ban, so it is not shown to visitors.
SELECT EXISTS (SELECT 1 FROM WorkshopBan
               WHERE workshop_id = @workshop_id AND lifted_at IS NULL) AS is_banned;

-- READ: all active workshop bans with the workshop title, its instructor, the
-- admin who imposed the ban and how many days it has been active, newest first
-- (admin's workshop ban page).
SELECT b.workshop_ban_id,
       w.title         AS workshop,
       i.full_name     AS instructor,
       b.reason,
       b.banned_at,
       a.full_name     AS banned_by,
       TIMESTAMPDIFF(DAY, b.banned_at, NOW()) AS days_active
FROM WorkshopBan b
JOIN Workshop w   ON w.workshop_id = b.workshop_id
JOIN Instructor i ON i.instructor_id = w.instructor_id
JOIN Admin a      ON a.admin_id = b.admin_id
WHERE b.lifted_at IS NULL
ORDER BY b.banned_at DESC;

-- UPDATE: another admin lifts the ban. lifted_at and lifted_by_admin_id are set
-- together (CHECK ck_workshop_ban_lift_admin). "lifted_at IS NULL" makes sure an
-- already lifted ban is not lifted a second time, and the WHERE on the primary
-- key changes only this one ban.
UPDATE WorkshopBan
SET lifted_at = NOW(),
    lifted_by_admin_id = @lifting_admin_id
WHERE workshop_ban_id = @workshop_ban_id AND lifted_at IS NULL;

-- The ban is still in the table as history, and the workshop is visible again.
SELECT * FROM WorkshopBan WHERE workshop_ban_id = @workshop_ban_id;
SELECT EXISTS (SELECT 1 FROM WorkshopBan
               WHERE workshop_id = @workshop_id AND lifted_at IS NULL) AS is_banned;

-- READ: full ban history of this workshop, including lifted bans, with the
-- admins who imposed and lifted each ban. Admin is joined twice; the lifting
-- admin uses a LEFT JOIN because an active ban has no lifting admin.
SELECT b.workshop_ban_id, b.reason,
       b.banned_at, ia.full_name AS banned_by,
       b.lifted_at, la.full_name AS lifted_by
FROM WorkshopBan b
JOIN Admin ia      ON ia.admin_id = b.admin_id
LEFT JOIN Admin la ON la.admin_id = b.lifted_by_admin_id
WHERE b.workshop_id = @workshop_id
ORDER BY b.banned_at DESC;

-- ---------------------------------------------------------------------------
-- Constraint demo: each statement below is EXPECTED TO FAIL.
-- ---------------------------------------------------------------------------

-- CHECK ck_workshop_ban_lift_admin: lifted_at without the lifting admin ...
-- ERROR 3819: Check constraint 'ck_workshop_ban_lift_admin' is violated.
INSERT INTO WorkshopBan (admin_id, workshop_id, reason, lifted_at)
VALUES (@admin_id, @workshop_id, 'Lifted by nobody', NOW());

-- ... and a lifting admin without lifted_at.
-- ERROR 3819: Check constraint 'ck_workshop_ban_lift_admin' is violated.
INSERT INTO WorkshopBan (admin_id, workshop_id, reason, lifted_by_admin_id)
VALUES (@admin_id, @workshop_id, 'Lift date missing', @lifting_admin_id);

-- CHECK ck_workshop_ban_lift_order: a ban cannot be lifted before it was imposed.
-- ERROR 3819: Check constraint 'ck_workshop_ban_lift_order' is violated.
INSERT INTO WorkshopBan (admin_id, workshop_id, reason, banned_at, lifted_at, lifted_by_admin_id)
VALUES (@admin_id, @workshop_id, 'Wrong dates', '2026-12-01 10:00:00', '2026-11-01 10:00:00', @lifting_admin_id);

-- NOT NULL: every ban needs a reason.
-- ERROR 1048: Column 'reason' cannot be null.
INSERT INTO WorkshopBan (admin_id, workshop_id, reason) VALUES (@admin_id, @workshop_id, NULL);

-- FOREIGN KEY fk_workshop_ban_workshop: the banned workshop must exist.
-- ERROR 1452: Cannot add or update a child row: a foreign key constraint fails.
INSERT INTO WorkshopBan (admin_id, workshop_id, reason) VALUES (@admin_id, 999999, 'Unknown workshop');

-- FOREIGN KEY fk_workshop_ban_admin: the admin who imposes the ban must exist.
-- ERROR 1452: Cannot add or update a child row: a foreign key constraint fails.
INSERT INTO WorkshopBan (admin_id, workshop_id, reason) VALUES (999999, @workshop_id, 'Unknown admin');

-- ON DELETE RESTRICT on workshop_id: a workshop that has ban history cannot be
-- deleted, so the history never loses its target.
-- ERROR 1451: Cannot delete or update a parent row: a foreign key constraint fails.
DELETE FROM Workshop WHERE workshop_id = @workshop_id;
