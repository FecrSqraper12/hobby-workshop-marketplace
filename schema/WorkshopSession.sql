-- WorkshopSession: one run (term) of a workshop, e.g. 1 Feb - 30 Apr, Saturdays 10:00-12:00.
-- Owner: Yusuf Taş
CREATE TABLE WorkshopSession (
    session_id  INT          NOT NULL AUTO_INCREMENT,
    workshop_id INT          NOT NULL,
    start_date  DATE         NOT NULL,
    end_date    DATE         NOT NULL,
    schedule    VARCHAR(100) NOT NULL,
    venue       VARCHAR(200) NOT NULL,
    capacity    INT          NOT NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_workshop_session PRIMARY KEY (session_id),
    CONSTRAINT fk_workshop_session_workshop FOREIGN KEY (workshop_id)
        REFERENCES Workshop (workshop_id) ON DELETE CASCADE,
    CONSTRAINT ck_workshop_session_capacity CHECK (capacity > 0),
    CONSTRAINT ck_workshop_session_dates CHECK (end_date >= start_date)
);
