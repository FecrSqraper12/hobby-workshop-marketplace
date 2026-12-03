-- Raw SQL CRUD operations on Reviews (FR-07: write, edit and delete own review).
-- Owner: Mehmet Karakuzu
--
-- Run in the MySQL prompt on freshly seeded data:
--   docker exec -it hwm-mysql mysql -u hwm_user -p hobby_workshop
-- The @variables stand for the values the Flask app will pass as %s parameters
-- (@student_id will be the logged-in student).

-- Demo values: a student who enrolled (active or dropped) in a run of a workshop
-- and has not reviewed that workshop yet.
SELECT e.student_id, s.workshop_id
FROM EnrollsIn e
JOIN WorkshopSession s ON s.session_id = e.session_id
WHERE NOT EXISTS (SELECT 1 FROM Reviews r
                  WHERE r.student_id = e.student_id AND r.workshop_id = s.workshop_id)
ORDER BY e.student_id, s.workshop_id
LIMIT 1
INTO @student_id, @workshop_id;

-- CREATE: the student writes a review. The row is inserted only if the student
-- has an enrollment (active or dropped) in one of the workshop's sessions, so a
-- student who never enrolled inserts 0 rows. The composite primary key
-- (student_id, workshop_id) rejects a second review of the same workshop.
INSERT INTO Reviews (student_id, workshop_id, rating, comment)
SELECT @student_id, @workshop_id, 5, 'Great class, the instructor explained everything clearly.'
FROM DUAL
WHERE EXISTS (SELECT 1
              FROM EnrollsIn e
              JOIN WorkshopSession s ON s.session_id = e.session_id
              WHERE e.student_id = @student_id AND s.workshop_id = @workshop_id);

-- READ: all reviews of a workshop with the reviewer's name, newest first
-- (shown on the workshop detail page).
SELECT st.full_name, r.rating, r.comment, r.reviewed_at
FROM Reviews r
JOIN Student st ON st.student_id = r.student_id
WHERE r.workshop_id = @workshop_id
ORDER BY r.reviewed_at DESC;

-- READ: average rating and number of reviews of the workshop.
SELECT ROUND(AVG(rating), 2) AS avg_rating, COUNT(*) AS review_count
FROM Reviews
WHERE workshop_id = @workshop_id;

-- UPDATE: the student edits their own review. reviewed_at is set to the time of
-- the edit. The WHERE on the full primary key changes only this student's review.
UPDATE Reviews
SET rating = 4,
    comment = 'Good class, but some sessions felt rushed.',
    reviewed_at = NOW()
WHERE student_id = @student_id AND workshop_id = @workshop_id;

SELECT * FROM Reviews WHERE student_id = @student_id AND workshop_id = @workshop_id;

-- DELETE: the student deletes their own review.
DELETE FROM Reviews
WHERE student_id = @student_id AND workshop_id = @workshop_id;

SELECT COUNT(*) AS still_there FROM Reviews
WHERE student_id = @student_id AND workshop_id = @workshop_id;

-- ---------------------------------------------------------------------------
-- Constraint demo: each statement below is EXPECTED TO FAIL.
-- ---------------------------------------------------------------------------

-- CHECK ck_reviews_rating: a rating must be between 1 and 5.
-- ERROR 3819: Check constraint 'ck_reviews_rating' is violated.
INSERT INTO Reviews (student_id, workshop_id, rating) VALUES (@student_id, @workshop_id, 6);

-- PRIMARY KEY (student_id, workshop_id): one review per student per workshop.
-- ERROR 1062: Duplicate entry for key 'Reviews.PRIMARY'.
INSERT INTO Reviews (student_id, workshop_id, rating)
SELECT student_id, workshop_id, 3 FROM Reviews LIMIT 1;

-- FOREIGN KEY fk_reviews_workshop: the workshop must exist.
-- ERROR 1452: Cannot add or update a child row: a foreign key constraint fails.
INSERT INTO Reviews (student_id, workshop_id, rating) VALUES (@student_id, 999999, 4);
