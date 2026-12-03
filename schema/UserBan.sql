CREATE TABLE UserBan (
    user_ban_id        INT          NOT NULL AUTO_INCREMENT,
    admin_id           INT          NOT NULL,
    student_id         INT          NULL,
    instructor_id      INT          NULL,
    reason             VARCHAR(500) NOT NULL,
    banned_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    lifted_at          DATETIME     NULL,
    lifted_by_admin_id INT          NULL,
    CONSTRAINT pk_user_ban PRIMARY KEY (user_ban_id),
    CONSTRAINT fk_user_ban_admin FOREIGN KEY (admin_id)
        REFERENCES Admin (admin_id) ON DELETE RESTRICT,
    CONSTRAINT fk_user_ban_student FOREIGN KEY (student_id)
        REFERENCES Student (student_id) ON DELETE RESTRICT,
    CONSTRAINT fk_user_ban_instructor FOREIGN KEY (instructor_id)
        REFERENCES Instructor (instructor_id) ON DELETE RESTRICT,
    CONSTRAINT fk_user_ban_lifted_by FOREIGN KEY (lifted_by_admin_id)
        REFERENCES Admin (admin_id) ON DELETE RESTRICT,
    CONSTRAINT ck_user_ban_one_target CHECK ((student_id IS NULL) <> (instructor_id IS NULL)),
    CONSTRAINT ck_user_ban_lift_order CHECK (lifted_at IS NULL OR lifted_at >= banned_at),
    CONSTRAINT ck_user_ban_lift_admin CHECK ((lifted_at IS NULL) = (lifted_by_admin_id IS NULL))
);
