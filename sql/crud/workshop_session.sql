-- CREATE: Create a new run (session) for an existing workshop (FR-03)
INSERT INTO WorkshopSession (workshop_id, start_date, end_date, schedule, venue, capacity)
VALUES (1, '2027-02-01', '2027-03-01', 'Saturdays 10:00-12:00', 'ITU Ayazaga Studio 101', 15);

-- READ: View all sessions of workshop 1 ordered by start date (FR-03)
SELECT session_id, workshop_id, start_date, end_date, schedule, venue, capacity, created_at
FROM WorkshopSession
WHERE workshop_id = 1
ORDER BY start_date;

-- UPDATE: Update the venue and capacity of a specific session (FR-03)
UPDATE WorkshopSession
SET venue = 'ITU Ayazaga Studio 204',
    capacity = 20
WHERE workshop_id = 1
  AND start_date = '2027-02-01';

-- DELETE: Delete a session that has no enrollments (FR-03)
-- Note: Deleting a session with EnrollsIn rows is rejected by ON DELETE RESTRICT.
DELETE FROM WorkshopSession
WHERE workshop_id = 1
  AND start_date = '2027-02-01';

-- DEMO EXTRA (Expected to FAIL): Violates CHECK (capacity > 0) and CHECK (end_date >= start_date)
-- INSERT INTO WorkshopSession (workshop_id, start_date, end_date, schedule, venue, capacity)
-- VALUES (1, '2027-04-10', '2027-04-01', 'Sundays 14:00-16:00', 'Test Venue', 0);
