-- Instructor: teacher accounts and their admin approval status.
-- Owner: Yahya Ara
CREATE TABLE Instructor (
    instructor_id     INT          NOT NULL AUTO_INCREMENT,
    full_name         VARCHAR(100) NOT NULL,
    email             VARCHAR(255) NOT NULL,
    password_hash     VARCHAR(255) NOT NULL,
    is_verified       BOOLEAN      NOT NULL DEFAULT FALSE,
    registered_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    approval_status   ENUM('PENDING', 'APPROVED', 'REJECTED') NOT NULL DEFAULT 'PENDING',
    approval_admin_id INT          NULL,
    CONSTRAINT pk_instructor PRIMARY KEY (instructor_id),
    CONSTRAINT uq_instructor_email UNIQUE (email),
    CONSTRAINT fk_instructor_approval_admin FOREIGN KEY (approval_admin_id)
        REFERENCES Admin (admin_id) ON DELETE RESTRICT,
    -- The deciding admin is recorded exactly when a decision has been made.
    CONSTRAINT ck_instructor_approval CHECK ((approval_status = 'PENDING') = (approval_admin_id IS NULL))
);
