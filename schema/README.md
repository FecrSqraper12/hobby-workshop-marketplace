# Database schema

One file per table, named exactly like the table (`Workshop.sql`, `EnrollsIn.sql`, ...).
Each file contains only the `CREATE TABLE` statement of that table.

- The source of truth is Section 6 of the Milestone 2 report (columns, types, keys, constraints).
- Name constraints explicitly: `pk_<table>`, `fk_<table>_<column>`, `uq_<table>_<column>`, `ck_<table>_<rule>`.
- `scripts/init_db.py` creates the tables in foreign-key order (`TABLE_ORDER`). If you add a
  new table, add it to that list too.

Rebuild the database at any time with `python -m scripts.init_db --seed`.
