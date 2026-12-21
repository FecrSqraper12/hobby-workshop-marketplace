-- Q-01 (FR-05): the catalog of visible workshops (approved, published, no active ban, approved
-- and not banned instructor) with category, instructor, the next open run, its free seats and
-- the average rating. A run is open while it has not ended and still has a free seat (the same
-- rule as enrollment). The next open run is the earliest such run. Both columns pick that one
-- run with the same filter and ORDER BY ... LIMIT 1, so the date and the seats belong together.
-- Set @category_id to a category id to filter, or leave it NULL for all categories.
SET @category_id = NULL;

SELECT w.workshop_id,
       w.title,
       c.name      AS category,
       i.full_name AS instructor,
       w.price,
       (SELECT s.start_date
        FROM WorkshopSession s
        WHERE s.workshop_id = w.workshop_id
          AND s.end_date >= CURRENT_DATE
          AND s.capacity > (SELECT COUNT(*) FROM EnrollsIn e
                            WHERE e.session_id = s.session_id AND e.status = 'ACTIVE')
        ORDER BY s.start_date, s.session_id
        LIMIT 1) AS next_run_start,
       (SELECT s.capacity - (SELECT COUNT(*) FROM EnrollsIn e
                             WHERE e.session_id = s.session_id AND e.status = 'ACTIVE')
        FROM WorkshopSession s
        WHERE s.workshop_id = w.workshop_id
          AND s.end_date >= CURRENT_DATE
          AND s.capacity > (SELECT COUNT(*) FROM EnrollsIn e
                            WHERE e.session_id = s.session_id AND e.status = 'ACTIVE')
        ORDER BY s.start_date, s.session_id
        LIMIT 1) AS free_seats_next_run,
       (SELECT ROUND(AVG(r.rating), 1) FROM Reviews r WHERE r.workshop_id = w.workshop_id) AS avg_rating,
       (SELECT COUNT(*) FROM Reviews r WHERE r.workshop_id = w.workshop_id) AS review_count
FROM Workshop w
JOIN Category c   ON c.category_id = w.category_id
JOIN Instructor i ON i.instructor_id = w.instructor_id
WHERE w.approval_status = 'APPROVED'
  AND w.is_published = TRUE
  AND NOT EXISTS (SELECT 1 FROM WorkshopBan b
                  WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL)
  AND EXISTS (SELECT 1 FROM Instructor vi
              WHERE vi.instructor_id = w.instructor_id AND vi.approval_status = 'APPROVED')
  AND NOT EXISTS (SELECT 1 FROM UserBan ub
                  WHERE ub.instructor_id = w.instructor_id AND ub.lifted_at IS NULL)
  AND (@category_id IS NULL OR w.category_id = @category_id)
ORDER BY next_run_start IS NULL, next_run_start, w.title;
