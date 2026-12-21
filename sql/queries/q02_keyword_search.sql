-- Q-02: Search visible workshops by keyword, optionally within a category,
-- best-rated first (FR-12).
-- Owner: Mehmet Karakuzu
--
-- Returns one row per matching workshop: title, category, instructor, price,
-- average rating (NULL if not reviewed yet) and number of reviews.
--
-- Techniques:
--   * JOIN Category and Instructor for the category and instructor names.
--   * LEFT JOIN Reviews with AVG / COUNT and GROUP BY, so workshops without
--     reviews are still returned (with avg_rating NULL and review_count 0).
--   * The same visibility rules as the catalog (Q-01): approved, published,
--     and a NOT EXISTS subquery that excludes workshops with an active ban.
--   * Keyword search with LIKE on the title or the description.
--   * Ordered by average rating (best first, unreviewed last), then by the
--     number of reviews and the title.
--
-- Parameters (%s in Flask): @keyword, and @category_id (NULL = all categories).
-- Run in the MySQL prompt; change the two SET lines to try other searches.

SET @keyword = 'beginner';
SET @category_id = NULL;

SELECT w.workshop_id,
       w.title,
       c.name                 AS category,
       i.full_name            AS instructor,
       w.price,
       ROUND(AVG(r.rating), 2) AS avg_rating,
       COUNT(r.rating)        AS review_count
FROM Workshop w
JOIN Category c        ON c.category_id = w.category_id
JOIN Instructor i      ON i.instructor_id = w.instructor_id
LEFT JOIN Reviews r    ON r.workshop_id = w.workshop_id
WHERE w.approval_status = 'APPROVED'
  AND w.is_published = TRUE
  AND NOT EXISTS (SELECT 1
                  FROM WorkshopBan b
                  WHERE b.workshop_id = w.workshop_id
                    AND b.lifted_at IS NULL)
  AND EXISTS (SELECT 1 FROM Instructor vi
              WHERE vi.instructor_id = w.instructor_id AND vi.approval_status = 'APPROVED')
  AND NOT EXISTS (SELECT 1 FROM UserBan ub
                  WHERE ub.instructor_id = w.instructor_id AND ub.lifted_at IS NULL)
  AND (w.title LIKE CONCAT('%', @keyword, '%')
       OR w.description LIKE CONCAT('%', @keyword, '%'))
  AND (@category_id IS NULL OR w.category_id = @category_id)
GROUP BY w.workshop_id, w.title, c.name, i.full_name, w.price
ORDER BY avg_rating IS NULL, avg_rating DESC, review_count DESC, w.title;
