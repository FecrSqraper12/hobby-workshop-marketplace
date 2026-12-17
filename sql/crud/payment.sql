-- Raw SQL for the payment step (FR-10: a student pays for a session in advance; #29).
-- Owner: Ahmet Emin Kaya
--
-- Payment data lives in EnrollsIn (amount_paid, payment_method), as decided in Milestone 2:
-- the payment is made in advance, so there is no separate Payment table. These are the
-- statements behind app/routes/payment.py. Card details are only checked by the
-- application and are never stored.
--
-- Run in the MySQL prompt on freshly seeded data:
--   docker exec -it hwm-mysql mysql -u hwm_user -p hobby_workshop
-- The @variables stand for the values the Flask app passes as %s parameters
-- (@student_id is the logged-in student).

-- Demo values: a student and an open session of a visible workshop with a free seat,
-- in which this student has no enrollment yet.
SELECT MIN(student_id) FROM Student INTO @student_id;

SELECT s.session_id FROM WorkshopSession s
JOIN Workshop w ON w.workshop_id = s.workshop_id
WHERE w.approval_status = 'APPROVED' AND w.is_published = TRUE
  AND NOT EXISTS (SELECT 1 FROM WorkshopBan b WHERE b.workshop_id = w.workshop_id AND b.lifted_at IS NULL)
  AND s.end_date >= CURRENT_DATE
  AND s.capacity > (SELECT COUNT(*) FROM EnrollsIn e WHERE e.session_id = s.session_id AND e.status = 'ACTIVE')
  AND NOT EXISTS (SELECT 1 FROM EnrollsIn e WHERE e.session_id = s.session_id AND e.student_id = @student_id)
ORDER BY s.session_id
LIMIT 1
INTO @session_id;

-- READ: the order summary on the checkout page.
SELECT s.session_id, s.start_date, s.end_date, s.schedule, s.venue,
       w.workshop_id, w.title, w.price,
       c.name AS category, i.full_name AS instructor
FROM WorkshopSession s
JOIN Workshop w   ON w.workshop_id = s.workshop_id
JOIN Category c   ON c.category_id = w.category_id
JOIN Instructor i ON i.instructor_id = w.instructor_id
WHERE s.session_id = @session_id;

-- CREATE: pay and enroll in one transaction. The session row is locked, so two students
-- cannot take the last seat at the same time; then the seat check is repeated and the
-- enrollment is inserted with amount_paid = the workshop price at this moment.
START TRANSACTION;
SELECT session_id FROM WorkshopSession WHERE session_id = @session_id FOR UPDATE;
INSERT INTO EnrollsIn (student_id, session_id, amount_paid, payment_method, status)
SELECT @student_id, s.session_id, w.price, 'CREDIT_CARD', 'ACTIVE'
FROM WorkshopSession s
JOIN Workshop w ON w.workshop_id = s.workshop_id
WHERE s.session_id = @session_id
  AND s.end_date >= CURRENT_DATE
  AND s.capacity > (SELECT COUNT(*) FROM EnrollsIn e WHERE e.session_id = s.session_id AND e.status = 'ACTIVE');
COMMIT;

-- READ: the receipt of this payment.
SELECT e.session_id, e.enrolled_at, e.amount_paid, e.payment_method, e.status, e.dropped_at,
       w.title, c.name AS category, i.full_name AS instructor, st.full_name AS student
FROM EnrollsIn e
JOIN Student st        ON st.student_id = e.student_id
JOIN WorkshopSession s ON s.session_id = e.session_id
JOIN Workshop w        ON w.workshop_id = s.workshop_id
JOIN Category c        ON c.category_id = w.category_id
JOIN Instructor i      ON i.instructor_id = w.instructor_id
WHERE e.student_id = @student_id AND e.session_id = @session_id;

-- READ: the student's payment history, newest first.
SELECT e.session_id, e.enrolled_at, e.amount_paid, e.payment_method, e.status, w.title
FROM EnrollsIn e
JOIN WorkshopSession s ON s.session_id = e.session_id
JOIN Workshop w        ON w.workshop_id = s.workshop_id
WHERE e.student_id = @student_id
ORDER BY e.enrolled_at DESC, e.session_id DESC;

-- READ: totals per payment method. WITH ROLLUP adds a final row whose payment_method is
-- NULL and holds the grand total. Dropped enrollments count: dropping out is not refunded.
SELECT payment_method, COUNT(*) AS payments, SUM(amount_paid) AS total
FROM EnrollsIn
WHERE student_id = @student_id
GROUP BY payment_method WITH ROLLUP;

-- ---------------------------------------------------------------------------
-- Constraint demo: each statement below is EXPECTED TO FAIL.
-- ---------------------------------------------------------------------------

-- CHECK ck_enrolls_in_amount: an amount cannot be negative.
-- ERROR 3819: Check constraint 'ck_enrolls_in_amount' is violated.
INSERT INTO EnrollsIn (student_id, session_id, amount_paid, payment_method)
SELECT MAX(student_id), @session_id, -10.00, 'CREDIT_CARD' FROM Student;

-- ENUM payment_method: only the three supported methods are accepted.
-- ERROR 1265: Data truncated for column 'payment_method'.
INSERT INTO EnrollsIn (student_id, session_id, amount_paid, payment_method)
SELECT MAX(student_id), @session_id, 100.00, 'CASH' FROM Student;

-- PRIMARY KEY (student_id, session_id): a student pays for a session only once.
-- ERROR 1062: Duplicate entry for key 'EnrollsIn.PRIMARY'.
INSERT INTO EnrollsIn (student_id, session_id, amount_paid, payment_method)
VALUES (@student_id, @session_id, 100.00, 'DEBIT_CARD');
