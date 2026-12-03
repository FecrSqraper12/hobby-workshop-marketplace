-- CREATE: Add a new hobby category (FR-04)
INSERT INTO Category (name, description)
VALUES ('Origami', 'Traditional and modern paper folding workshops');

-- READ: List all categories ordered by name (FR-04)
SELECT category_id, name, description
FROM Category
ORDER BY name;

-- UPDATE: Rename the newly added category and update its description (FR-04)
UPDATE Category
SET name = 'Paper Craft & Origami',
    description = 'Paper folding, quilling, and paper craft workshops'
WHERE name = 'Origami';

-- DELETE: Remove the test category by its name (FR-04)
-- Note: Deleting a category still referenced by a Workshop is rejected by ON DELETE RESTRICT.
DELETE FROM Category
WHERE name = 'Paper Craft & Origami';
