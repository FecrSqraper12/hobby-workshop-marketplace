-- Q-05 (FR-07): the workshops a student enrolled in (active or dropped) but has not reviewed
-- yet, to prompt them for a review. A student may have taken several runs of one workshop.
-- Only runs that have started count, because a review is allowed once a run has started,
-- and only workshops students can still see (the catalog's visibility rule).
SET @student_id = (SELECT MIN(student_id) FROM EnrollsIn);

SELECT DISTINCT w.workshop_id, w.title
FROM EnrollsIn e
JOIN WorkshopSession s ON s.session_id = e.session_id
JOIN Workshop w        ON w.workshop_id = s.workshop_id
WHERE e.student_id = @student_id
  AND s.start_date <= CURRENT_DATE
  AND w.approval_status = 'APPROVED'
  AND w.is_published = TRUE
  AND NOT EXISTS (SELECT 1 FROM WorkshopBan b
                  WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL)
  AND EXISTS (SELECT 1 FROM Instructor vi
              WHERE vi.instructor_id = w.instructor_id AND vi.approval_status = 'APPROVED')
  AND NOT EXISTS (SELECT 1 FROM UserBan ub
                  WHERE ub.instructor_id = w.instructor_id AND ub.lifted_at IS NULL)
  AND NOT EXISTS (SELECT 1 FROM Reviews r
                  WHERE r.student_id = e.student_id AND r.workshop_id = s.workshop_id)
ORDER BY w.title;
