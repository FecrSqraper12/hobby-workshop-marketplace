-- Wishlists: workshops saved by students (M:N Student - Workshop).
-- Owner: Yahya Ara
CREATE TABLE Wishlists (
    student_id  INT      NOT NULL,
    workshop_id INT      NOT NULL,
    added_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_wishlists PRIMARY KEY (student_id, workshop_id),
    CONSTRAINT fk_wishlists_student FOREIGN KEY (student_id)
        REFERENCES Student (student_id) ON DELETE CASCADE,
    CONSTRAINT fk_wishlists_workshop FOREIGN KEY (workshop_id)
        REFERENCES Workshop (workshop_id) ON DELETE CASCADE
);
