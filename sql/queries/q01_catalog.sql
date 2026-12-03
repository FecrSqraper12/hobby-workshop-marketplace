-- Q-01 (FR-05): the catalog of visible workshops (approved, published, no active ban) with
-- category, instructor, the next upcoming run, its free seats and the average rating.
-- Set @category_id to a category id to filter, or leave it NULL for all categories.
SET @category_id = NULL;

SELECT w.workshop_id,
       w.title,
       c.name      AS category,
       i.full_name AS instructor,
       w.price,
       (SELECT MIN(s.start_date)
        FROM WorkshopSession s
        WHERE s.workshop_id = w.workshop_id AND s.start_date >= CURRENT_DATE) AS next_run_start,
       (SELECT s.capacity - (SELECT COUNT(*) FROM EnrollsIn e
                             WHERE e.session_id = s.session_id AND e.status = 'ACTIVE')
        FROM WorkshopSession s
        WHERE s.workshop_id = w.workshop_id AND s.start_date >= CURRENT_DATE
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
  AND (@category_id IS NULL OR w.category_id = @category_id)
ORDER BY next_run_start IS NULL, next_run_start, w.title;
