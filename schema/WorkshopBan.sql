CREATE TABLE WorkshopBan (
    workshop_ban_id    INT          NOT NULL AUTO_INCREMENT,
    admin_id           INT          NOT NULL,
    workshop_id        INT          NOT NULL,
    reason             VARCHAR(500) NOT NULL,
    banned_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    lifted_at          DATETIME     NULL,
    lifted_by_admin_id INT          NULL,
    CONSTRAINT pk_workshop_ban PRIMARY KEY (workshop_ban_id),
    CONSTRAINT fk_workshop_ban_admin FOREIGN KEY (admin_id)
        REFERENCES Admin (admin_id) ON DELETE RESTRICT,
    CONSTRAINT fk_workshop_ban_workshop FOREIGN KEY (workshop_id)
        REFERENCES Workshop (workshop_id) ON DELETE RESTRICT,
    CONSTRAINT fk_workshop_ban_lifted_by FOREIGN KEY (lifted_by_admin_id)
        REFERENCES Admin (admin_id) ON DELETE RESTRICT,
    CONSTRAINT ck_workshop_ban_lift_order CHECK (lifted_at IS NULL OR lifted_at >= banned_at),
    CONSTRAINT ck_workshop_ban_lift_admin CHECK ((lifted_at IS NULL) = (lifted_by_admin_id IS NULL))
);
