-- Workshop: workshop listings created by instructors.
-- Owner: Yahya Ara
CREATE TABLE Workshop (
    workshop_id       INT           NOT NULL AUTO_INCREMENT,
    instructor_id     INT           NOT NULL,
    category_id       INT           NOT NULL,
    title             VARCHAR(150)  NOT NULL,
    description       TEXT          NULL,
    price             DECIMAL(10,2) NOT NULL,
    is_published      BOOLEAN       NOT NULL DEFAULT FALSE,
    approval_status   ENUM('PENDING', 'APPROVED', 'REJECTED') NOT NULL DEFAULT 'PENDING',
    approval_admin_id INT           NULL,
    created_at        DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_workshop PRIMARY KEY (workshop_id),
    CONSTRAINT fk_workshop_instructor FOREIGN KEY (instructor_id)
        REFERENCES Instructor (instructor_id) ON DELETE CASCADE,
    CONSTRAINT fk_workshop_category FOREIGN KEY (category_id)
        REFERENCES Category (category_id) ON DELETE RESTRICT,
    CONSTRAINT fk_workshop_approval_admin FOREIGN KEY (approval_admin_id)
        REFERENCES Admin (admin_id) ON DELETE RESTRICT,
    CONSTRAINT ck_workshop_title CHECK (title <> ''),
    CONSTRAINT ck_workshop_price CHECK (price >= 0),
    CONSTRAINT ck_workshop_approval CHECK ((approval_status = 'PENDING') = (approval_admin_id IS NULL))
);
