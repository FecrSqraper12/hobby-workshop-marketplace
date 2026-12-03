-- EnrollsIn CRUD (FR-06): a student enrolls in a run, views their enrollments and drops out.
SET @student_id = (SELECT MIN(student_id) FROM Student WHERE is_verified = TRUE);
-- a run that has not ended, of a visible workshop, which the student is not enrolled in yet
SET @session_id = (SELECT MIN(s.session_id)
                   FROM WorkshopSession s
                   JOIN Workshop w ON w.workshop_id = s.workshop_id
                   WHERE s.end_date >= CURRENT_DATE
                     AND w.approval_status = 'APPROVED' AND w.is_published = TRUE
                     AND s.session_id NOT IN (SELECT session_id FROM EnrollsIn WHERE student_id = @student_id));

-- CREATE: enroll and pay in advance; the run is locked so two students cannot take the last seat
START TRANSACTION;
SELECT capacity FROM WorkshopSession WHERE session_id = @session_id FOR UPDATE;
INSERT INTO EnrollsIn (student_id, session_id, amount_paid, payment_method)
SELECT @student_id, s.session_id, w.price, 'CREDIT_CARD'
FROM WorkshopSession s
JOIN Workshop w ON w.workshop_id = s.workshop_id
WHERE s.session_id = @session_id
  AND s.end_date >= CURRENT_DATE
  AND (SELECT COUNT(*) FROM EnrollsIn e
       WHERE e.session_id = s.session_id AND e.status = 'ACTIVE') < s.capacity;
SELECT ROW_COUNT() AS enrolled;
COMMIT;

-- READ: the student's enrollments, including dropped ones
SELECT e.session_id, w.title, s.start_date, s.end_date, e.amount_paid, e.payment_method, e.status, e.dropped_at
FROM EnrollsIn e
JOIN WorkshopSession s ON s.session_id = e.session_id
JOIN Workshop w ON w.workshop_id = s.workshop_id
WHERE e.student_id = @student_id
ORDER BY s.start_date DESC;

-- UPDATE: drop out of a run that has not ended; the row and the payment are kept, no refund
UPDATE EnrollsIn e
JOIN WorkshopSession s ON s.session_id = e.session_id
SET e.status = 'DROPPED', e.dropped_at = NOW()
WHERE e.student_id = @student_id
  AND e.session_id = @session_id
  AND e.status = 'ACTIVE'
  AND s.end_date >= CURRENT_DATE;
