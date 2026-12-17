# NFR-07: Separate backup database

> An entire separate backup database shall be maintained where all tables will be exactly
> mimicked, that can be switched to seamlessly in the case of data failure. (Milestone 1)

Owner: Ahmet Emin Kaya (#47)

## Design

| Part | Where | What it does |
|---|---|---|
| Backup server | `db_backup` in `docker-compose.yml` | A second MySQL 8.0 server (`hwm-mysql-backup`, port `3308`) with **its own volume** `db_backup_data`, so losing the primary container or its volume does not touch it. Same database name and account as the primary. |
| Copy and check | `scripts/backup_db.py` | Copies every table of the primary into the backup and verifies them. Raw SQL through `mysql-connector`, no ORM and no `mysqldump`. |
| Switch | `DB_TARGET` in `.env`, read by `app/config.py` | `DB_TARGET=primary` (default) or `DB_TARGET=backup`. Flask and `scripts.init_db` connect to that database; nothing else changes. |

How `python -m scripts.backup_db` makes an **exact copy**:

1. It reads the primary inside `START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY`. All
   tables are copied as they were at the same moment, even if the app writes meanwhile,
   and the primary is never written.
2. It drops every table of the backup and recreates each one with the primary's own
   `SHOW CREATE TABLE` statement, so columns, types, primary and foreign keys, `CHECK`
   constraints, `ENUM`s, defaults and `AUTO_INCREMENT` counters are the same.
3. It copies the rows table by table in foreign-key order (`TABLE_ORDER` of
   `scripts/init_db.py`), 1,000 rows per `INSERT`, with `FOREIGN_KEY_CHECKS` off only while
   copying.
4. It **verifies** every table: the same `COUNT(*)` and the same `CHECKSUM TABLE` value on
   both servers. It also compares the **schema** through `information_schema`: every column
   (type, `NULL`, default, character set and collation), every `CHECK` constraint, every key
   and foreign key with its `ON DELETE` / `ON UPDATE` rule, and the table options. If
   anything differs or a table is missing, it prints `DIFF` and exits with status 1.

## Commands

```bash
docker compose up -d                                   # starts db and db_backup
python -m scripts.init_db --seed                       # primary with sample data
python -m scripts.backup_db                            # copy primary -> backup and verify
python -m scripts.backup_db --verify                   # only compare the two
python -m scripts.backup_db --report docs/backup/nfr-07-results.md   # save the result table
```

After the primary is repaired, copy the backup back (this replaces every table of the
primary, so it asks for `--yes`):

```bash
python -m scripts.backup_db --restore --yes
```

## Demo: switching to the backup after a failure

1. `python -m scripts.backup_db` shows `ok` for all 11 tables and "Backup and primary are
   identical."
2. Simulate a data failure: `docker stop hwm-mysql`. The app now fails with
   "Can't connect to MySQL server".
3. Switch: set `DB_TARGET=backup` in `.env` and restart Flask (`python run.py`). The catalog,
   logins and every page work again on the backup, with the same data.
4. Repair: `docker start hwm-mysql`, then `python -m scripts.backup_db --restore --yes` copies
   anything written to the backup in the meantime back to the primary. Set
   `DB_TARGET=primary` and restart Flask.

Run `python -m scripts.backup_db` again after any change to the data (for example after each
`init_db --seed`), so that the backup stays current.

## Results

[`nfr-07-results.md`](nfr-07-results.md) has a real run on MySQL 8.0.46: the 1x copy (6,508
rows, 3.0 s) and the 10x copy (64,829 rows, 7.3 s) with identical row counts, checksums and
schema on both servers, the switch-over above, and a check that a schema change on the
backup is detected. To repeat it, run
`python -m scripts.backup_db --report docs/backup/nfr-07-results.md` on seeded data.

## Limits

- The backup is a snapshot taken when the script runs, not live replication: rows written
  to the primary after the last run are not in the backup until the next run.
- Switching needs a Flask restart (one line in `.env`); the backup does not take over
  automatically.
- Both containers run on the same machine here. In production the backup server would be on
  another machine; only `BACKUP_MYSQL_HOST` (and the account settings) would change.
