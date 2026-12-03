-- Category: workshop categories used for filtering and search.
-- Owner: Yusuf Taş
CREATE TABLE Category (
    category_id INT          NOT NULL AUTO_INCREMENT,
    name        VARCHAR(50)  NOT NULL,
    description VARCHAR(255) NULL,
    CONSTRAINT pk_category PRIMARY KEY (category_id),
    CONSTRAINT uq_category_name UNIQUE (name)
);
