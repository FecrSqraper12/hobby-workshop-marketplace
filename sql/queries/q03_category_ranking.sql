-- Q-03 (FR-05, FR-07): List visible workshops of each category ordered by average rating.
-- Returns every category with its approved, published, non-banned workshops,
-- along with their average rating and review count, ordered by category name
-- and highest average rating first (unreviewed workshops last).

SELECT
    c.category_id,
    c.name AS category_name,
    w.workshop_id,
    w.title AS workshop_title,
    w.price,
    ROUND(AVG(r.rating), 2) AS avg_rating,
    COUNT(r.rating) AS review_count
FROM Category c
JOIN Workshop w
    ON w.category_id = c.category_id
LEFT JOIN Reviews r
    ON r.workshop_id = w.workshop_id
WHERE w.approval_status = 'APPROVED'
  AND w.is_published = TRUE
  AND NOT EXISTS (
      SELECT 1
      FROM WorkshopBan wb
      WHERE wb.workshop_id = w.workshop_id
        AND wb.lifted_at IS NULL
  )
  AND EXISTS (SELECT 1 FROM Instructor vi
              WHERE vi.instructor_id = w.instructor_id AND vi.approval_status = 'APPROVED')
  AND NOT EXISTS (SELECT 1 FROM UserBan ub
                  WHERE ub.instructor_id = w.instructor_id AND ub.lifted_at IS NULL)
GROUP BY
    c.category_id,
    c.name,
    w.workshop_id,
    w.title,
    w.price
ORDER BY
    c.name ASC,
    (AVG(r.rating) IS NULL) ASC,
    avg_rating DESC,
    review_count DESC,
    w.title ASC;
