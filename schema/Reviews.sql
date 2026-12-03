CREATE TABLE Reviews (
    student_id  INT      NOT NULL,
    workshop_id INT      NOT NULL,
    rating      TINYINT  NOT NULL,
    comment     TEXT     NULL,
    reviewed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_reviews PRIMARY KEY (student_id, workshop_id),
    CONSTRAINT fk_reviews_student FOREIGN KEY (student_id)
        REFERENCES Student (student_id) ON DELETE CASCADE,
    CONSTRAINT fk_reviews_workshop FOREIGN KEY (workshop_id)
        REFERENCES Workshop (workshop_id) ON DELETE CASCADE,
    CONSTRAINT ck_reviews_rating CHECK (rating BETWEEN 1 AND 5)
);
