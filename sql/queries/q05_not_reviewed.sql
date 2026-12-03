-- Q-05 (FR-07): the workshops a student enrolled in (active or dropped) but has not reviewed
-- yet, to prompt them for a review. A student may have taken several runs of one workshop.
SET @student_id = (SELECT MIN(student_id) FROM EnrollsIn);

SELECT DISTINCT w.workshop_id, w.title
FROM EnrollsIn e
JOIN WorkshopSession s ON s.session_id = e.session_id
JOIN Workshop w        ON w.workshop_id = s.workshop_id
WHERE e.student_id = @student_id
  AND NOT EXISTS (SELECT 1 FROM Reviews r
                  WHERE r.student_id = e.student_id AND r.workshop_id = s.workshop_id)
ORDER BY w.title;
