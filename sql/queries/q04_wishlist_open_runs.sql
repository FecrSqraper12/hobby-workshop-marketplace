-- Q-04 (FR-05, FR-06, FR-11): the workshops on a student's wishlist that can be enrolled in
-- right now, i.e. visible workshops with at least one run that has not ended and still has
-- free seats. Also shows the start date of the earliest such run.
SET @student_id = (SELECT student_id FROM Wishlists GROUP BY student_id ORDER BY COUNT(*) DESC, student_id LIMIT 1);

SELECT w.workshop_id,
       w.title,
       w.price,
       wl.added_at,
       (SELECT MIN(s.start_date)
        FROM WorkshopSession s
        WHERE s.workshop_id = w.workshop_id
          AND s.end_date >= CURRENT_DATE
          AND s.capacity > (SELECT COUNT(*) FROM EnrollsIn e
                            WHERE e.session_id = s.session_id AND e.status = 'ACTIVE')
       ) AS earliest_open_run_start
FROM Wishlists wl
JOIN Workshop w ON w.workshop_id = wl.workshop_id
WHERE wl.student_id = @student_id
  AND w.approval_status = 'APPROVED'
  AND w.is_published = TRUE
  AND NOT EXISTS (SELECT 1 FROM WorkshopBan b
                  WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL)
  AND EXISTS (SELECT 1 FROM Instructor vi
              WHERE vi.instructor_id = w.instructor_id AND vi.approval_status = 'APPROVED')
  AND NOT EXISTS (SELECT 1 FROM UserBan ub
                  WHERE ub.instructor_id = w.instructor_id AND ub.lifted_at IS NULL)
  AND EXISTS (SELECT 1
              FROM WorkshopSession s
              WHERE s.workshop_id = w.workshop_id
                AND s.end_date >= CURRENT_DATE
                AND s.capacity > (SELECT COUNT(*) FROM EnrollsIn e
                                  WHERE e.session_id = s.session_id AND e.status = 'ACTIVE'))
ORDER BY wl.added_at DESC;
