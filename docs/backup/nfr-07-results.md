# NFR-07 results

Run of `scripts/backup_db.py` against real MySQL in Docker. The tables below are the
script's own `--report` output, unchanged.

Host: Windows 11 (10.0.26300), Docker Desktop 4.103.0 (WSL 2)
MySQL: Docker `mysql:8.0` = 8.0.46 on both servers (`hwm-mysql` port 3306, `hwm-mysql-backup` port 3308)
Data: `python -m scripts.init_db --seed` (1x) and `--seed --scale 10` (10x)

## 1x data: 3.04 s

Run on 2026-12-17 23:45:27: `primary (127.0.0.1:3306/hobby_workshop)` → `backup (127.0.0.1:3308/hobby_workshop)`.

| Table | Source rows | Backup rows | Source checksum | Backup checksum | Match |
| --- | ---: | ---: | ---: | ---: | :---: |
| Admin | 3 | 3 | 103368111 | 103368111 | yes |
| Student | 500 | 500 | 2742106256 | 2742106256 | yes |
| Instructor | 60 | 60 | 1447018364 | 1447018364 | yes |
| Category | 12 | 12 | 2946407549 | 2946407549 | yes |
| Workshop | 200 | 200 | 673047438 | 673047438 | yes |
| WorkshopSession | 510 | 510 | 3776977807 | 3776977807 | yes |
| EnrollsIn | 3000 | 3000 | 1727476048 | 1727476048 | yes |
| Reviews | 1200 | 1200 | 1351990924 | 1351990924 | yes |
| Wishlists | 1000 | 1000 | 2509945550 | 2509945550 | yes |
| UserBan | 15 | 15 | 455297622 | 455297622 | yes |
| WorkshopBan | 8 | 8 | 1107655213 | 1107655213 | yes |

Tables: 11, rows in source: 6508, all equal: yes

| Schema (information_schema) | Entries in source | Match |
| --- | ---: | :---: |
| columns | 69 | yes |
| check constraints | 14 | yes |
| keys | 36 | yes |
| foreign key rules | 18 | yes |
| tables | 11 | yes |

## 10x data: 7.31 s

Run on 2026-12-17 23:45:58: `primary (127.0.0.1:3306/hobby_workshop)` → `backup (127.0.0.1:3308/hobby_workshop)`.

| Table | Source rows | Backup rows | Source checksum | Backup checksum | Match |
| --- | ---: | ---: | ---: | ---: | :---: |
| Admin | 3 | 3 | 28716974 | 28716974 | yes |
| Student | 5000 | 5000 | 109507808 | 109507808 | yes |
| Instructor | 600 | 600 | 1973829576 | 1973829576 | yes |
| Category | 12 | 12 | 2946407549 | 2946407549 | yes |
| Workshop | 2000 | 2000 | 863885431 | 863885431 | yes |
| WorkshopSession | 4984 | 4984 | 1054715702 | 1054715702 | yes |
| EnrollsIn | 30000 | 30000 | 4280468427 | 4280468427 | yes |
| Reviews | 12000 | 12000 | 2395146651 | 2395146651 | yes |
| Wishlists | 10000 | 10000 | 4072064582 | 4072064582 | yes |
| UserBan | 150 | 150 | 205253887 | 205253887 | yes |
| WorkshopBan | 80 | 80 | 2853019108 | 2853019108 | yes |

Tables: 11, rows in source: 64829, all equal: yes

| Schema (information_schema) | Entries in source | Match |
| --- | ---: | :---: |
| columns | 69 | yes |
| check constraints | 14 | yes |
| keys | 36 | yes |
| foreign key rules | 18 | yes |
| tables | 11 | yes |

## Switch-over after a data failure (1x data)

Steps of `docs/backup/nfr-07.md`, run with the Flask test client:

| Step | What happened |
| --- | --- |
| 1. Backup | `python -m scripts.backup_db`: 11 tables identical. |
| 2. Failure | `docker stop hwm-mysql`. With `DB_TARGET=primary` the app fails: `2013: Lost connection to MySQL server`. |
| 3. Switch | `DB_TARGET=backup`: `/health` answers 200 from port 3308 with all 11 tables and their row counts; `/catalog` lists the same 157 workshops as the primary. An admin bans a workshop on the backup (302, row written). |
| 4. Repair | `docker start hwm-mysql`. `--verify` reports `DIFF WorkshopBan: 8 / 9 rows` and exits 1. `--restore` without `--yes` is refused; `--restore --yes` copies 6,509 rows back in 2.18 s, and the ban written during the failure is now on the primary. |
| 5. Back | `DB_TARGET=primary`: `/health` 200 with `WorkshopBan` 9 rows; `--verify`: identical. |

## The check catches schema changes

`ALTER TABLE WorkshopBan MODIFY reason VARCHAR(400) NOT NULL` and `DROP CHECK ck_workshop_ban_lift_order`
on the backup only (rows unchanged): `--verify` reports `DIFF schema columns` and `DIFF schema check constraints`
and exits 1. A new `python -m scripts.backup_db` makes both identical again.
