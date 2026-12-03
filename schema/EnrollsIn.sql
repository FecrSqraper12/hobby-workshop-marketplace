CREATE TABLE EnrollsIn (
    student_id     INT           NOT NULL,
    session_id     INT           NOT NULL,
    enrolled_at    DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    amount_paid    DECIMAL(10,2) NOT NULL,
    payment_method ENUM('CREDIT_CARD', 'DEBIT_CARD', 'BANK_TRANSFER') NOT NULL,
    status         ENUM('ACTIVE', 'DROPPED') NOT NULL DEFAULT 'ACTIVE',
    dropped_at     DATETIME      NULL,
    CONSTRAINT pk_enrolls_in PRIMARY KEY (student_id, session_id),
    CONSTRAINT fk_enrolls_in_student FOREIGN KEY (student_id)
        REFERENCES Student (student_id) ON DELETE RESTRICT,
    CONSTRAINT fk_enrolls_in_session FOREIGN KEY (session_id)
        REFERENCES WorkshopSession (session_id) ON DELETE RESTRICT,
    CONSTRAINT ck_enrolls_in_amount CHECK (amount_paid >= 0),
    CONSTRAINT ck_enrolls_in_dropped CHECK ((status = 'DROPPED') = (dropped_at IS NOT NULL))
);
