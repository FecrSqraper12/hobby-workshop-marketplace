-- Workshop CRUD (FR-02): an instructor creates, reads, edits, unpublishes and deletes
-- their own workshop. @instructor_id is the logged-in instructor.
SET @instructor_id = (SELECT MIN(instructor_id) FROM Instructor WHERE approval_status = 'APPROVED');

-- CREATE: a new workshop starts unpublished and pending admin approval (column defaults)
INSERT INTO Workshop (instructor_id, category_id, title, description, price)
VALUES (@instructor_id,
        (SELECT category_id FROM Category WHERE name = 'Pottery'),
        'Beginner Wheel Throwing',
        'Learn to center clay and throw simple bowls on the pottery wheel.',
        750.00);
SET @workshop_id = LAST_INSERT_ID();

-- READ: the instructor's workshops, newest first
SELECT w.workshop_id, w.title, c.name AS category, w.price, w.is_published, w.approval_status
FROM Workshop w
JOIN Category c ON c.category_id = w.category_id
WHERE w.instructor_id = @instructor_id
ORDER BY w.created_at DESC, w.workshop_id DESC;

-- UPDATE: edit the title and price (only the owner can edit)
UPDATE Workshop
SET title = 'Wheel Throwing for Beginners', price = 800.00
WHERE workshop_id = @workshop_id AND instructor_id = @instructor_id;

-- UPDATE: unpublish (stops new enrollments, existing ones stay)
UPDATE Workshop
SET is_published = FALSE
WHERE workshop_id = @workshop_id AND instructor_id = @instructor_id;

-- DELETE: only an unpublished workshop of the owner with no enrollments in any of its runs
DELETE FROM Workshop
WHERE workshop_id = @workshop_id
  AND instructor_id = @instructor_id
  AND is_published = FALSE
  AND NOT EXISTS (SELECT 1
                  FROM WorkshopSession s
                  JOIN EnrollsIn e ON e.session_id = s.session_id
                  WHERE s.workshop_id = Workshop.workshop_id);
