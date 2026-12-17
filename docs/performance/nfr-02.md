# NFR-02 search and filtering benchmark

Target from [Issue #42](https://github.com/FecrSqraper12/hobby-workshop-marketplace/issues/42). At least 95% of requests must return successfully within 2 seconds in each scenario.

## Reproduction

```powershell
.\.venv\Scripts\python.exe -m scripts.benchmark_search --output docs/performance/nfr-02.md
```

Run from the repository root with the project Python dependencies installed, Docker running, and the local `mysql:8.0` image available. The benchmark creates a disposable container with a random name and an ephemeral loopback port, seeds a new schema, and removes the container on exit.

## Environment

- UTC date and time `2026-12-17T16:24:13+00:00`
- Application commit `32c91488bc3da978ad78d00fd408ad4c665d3260`
- Host Windows-11-10.0.26300-SP0 with 13th Gen Intel(R) Core(TM) i7-13700HX and 24 logical CPUs
- Docker 28.4.0 with 24 CPUs and 7.6 GiB assigned
- MySQL 8.0.46 with utf8mb4_unicode_ci. Image `sha256:7dcddc01f13bab2f15cde676d44d01f61fc9f99fe7785e86196dfc07d358ae2b`
- Python 3.12.4, Flask 3.1.3, mysql-connector-python 9.7.0
- Standard 1× repository seed with RNG seed 302. 11 tables, 6,508 rows total

| Table | Rows |
| --- | ---: |
| Admin | 3 |
| Student | 500 |
| Instructor | 60 |
| Category | 12 |
| Workshop | 200 |
| WorkshopSession | 510 |
| EnrollsIn | 3,000 |
| Reviews | 1,200 |
| Wishlists | 1,000 |
| UserBan | 15 |
| WorkshopBan | 8 |

## HTTP results

Guest GET requests over loopback to the running Flask app, one request at a time. Each scenario had 10 warm-ups followed by 200 measured requests. Timing spans TCP connection, request, Flask and MySQL work, and the full response body. Result validation runs after the timer and checks HTTP 200, visible workshop IDs, order with ties allowed, and the empty-state message. HTTP and validation failures count against the two-second success rate. Percentiles use nearest rank. Latency includes every measured attempt.

| Scenario | Endpoint | Rows | Requests | OK | Errors | Min (ms) | Max (ms) | Mean (ms) | Median (ms) | p95 (ms) | p99 (ms) | OK ≤ 2 s | Result |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Common keyword | `/search?q=workshop` | 157 | 200 | 200 | 0 | 102.148 | 239.618 | 150.909 | 150.167 | 177.683 | 193.766 | 100.0% | PASS |
| Rare keyword | `/search?q=crochet+amigurumi` | 1 | 200 | 200 | 0 | 81.077 | 183.891 | 125.275 | 125.167 | 155.342 | 172.269 | 100.0% | PASS |
| No matches | `/search?q=kindling-nfr02-no-match-8f41` | 0 | 200 | 200 | 0 | 79.565 | 195.192 | 128.045 | 128.923 | 150.923 | 168.686 | 100.0% | PASS |
| Category filter (Cooking) | `/catalog?category_id=5` | 17 | 200 | 200 | 0 | 79.162 | 194.207 | 127.994 | 128.127 | 152.083 | 176.707 | 100.0% | PASS |
| Keyword and category | `/search?q=workshop&category_id=5` | 17 | 200 | 200 | 0 | 78.476 | 192.235 | 125.272 | 125.477 | 151.054 | 173.711 | 100.0% | PASS |

## MySQL diagnostics

Plans use the Flask SQL and identical parameters. EXPLAIN output is diagnostic and is excluded from HTTP timings.

### Indexes

| Table | Key and columns |
| --- | --- |
| Category | `PRIMARY(category_id)`, `uq_category_name(name)` |
| Workshop | `PRIMARY(workshop_id)`, `fk_workshop_instructor(instructor_id)`, `fk_workshop_category(category_id)`, `fk_workshop_approval_admin(approval_admin_id)` |
| WorkshopSession | `PRIMARY(session_id)`, `fk_workshop_session_workshop(workshop_id)` |
| EnrollsIn | `PRIMARY(student_id, session_id)`, `fk_enrolls_in_session(session_id)` |
| Reviews | `PRIMARY(student_id, workshop_id)`, `fk_reviews_workshop(workshop_id)` |
| WorkshopBan | `PRIMARY(workshop_ban_id)`, `fk_workshop_ban_admin(admin_id)`, `fk_workshop_ban_workshop(workshop_id)`, `fk_workshop_ban_lifted_by(lifted_by_admin_id)` |
| Instructor | `PRIMARY(instructor_id)`, `uq_instructor_email(email)`, `fk_instructor_approval_admin(approval_admin_id)` |

### Query plans

#### Common keyword

| Select type | Table | Access | Key | Rows | Extra |
| --- | --- | --- | --- | ---: | --- |
| PRIMARY | w | ALL | — | 200 | Using where; Using temporary; Using filesort |
| PRIMARY | b | ALL | — | 8 | Using where; Not exists; Using join buffer (hash join) |
| PRIMARY | c | eq_ref | PRIMARY | 1 | — |
| PRIMARY | i | eq_ref | PRIMARY | 1 | — |
| PRIMARY | r | ref | fk_reviews_workshop | 9 | — |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where; Using filesort |
| DEPENDENT SUBQUERY | e | ref | fk_enrolls_in_session | 8 | Using where |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where; Using filesort |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where |

#### Rare keyword

| Select type | Table | Access | Key | Rows | Extra |
| --- | --- | --- | --- | ---: | --- |
| PRIMARY | w | ALL | — | 200 | Using where; Using temporary; Using filesort |
| PRIMARY | b | ALL | — | 8 | Using where; Not exists; Using join buffer (hash join) |
| PRIMARY | c | eq_ref | PRIMARY | 1 | — |
| PRIMARY | i | eq_ref | PRIMARY | 1 | — |
| PRIMARY | r | ref | fk_reviews_workshop | 9 | — |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where; Using filesort |
| DEPENDENT SUBQUERY | e | ref | fk_enrolls_in_session | 8 | Using where |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where; Using filesort |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where |

#### No matches

| Select type | Table | Access | Key | Rows | Extra |
| --- | --- | --- | --- | ---: | --- |
| PRIMARY | w | ALL | — | 200 | Using where; Using temporary; Using filesort |
| PRIMARY | b | ALL | — | 8 | Using where; Not exists; Using join buffer (hash join) |
| PRIMARY | c | eq_ref | PRIMARY | 1 | — |
| PRIMARY | i | eq_ref | PRIMARY | 1 | — |
| PRIMARY | r | ref | fk_reviews_workshop | 9 | — |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where; Using filesort |
| DEPENDENT SUBQUERY | e | ref | fk_enrolls_in_session | 8 | Using where |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where; Using filesort |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where |

#### Category filter (Cooking)

| Select type | Table | Access | Key | Rows | Extra |
| --- | --- | --- | --- | ---: | --- |
| PRIMARY | c | const | PRIMARY | 1 | Using temporary; Using filesort |
| PRIMARY | w | ref | fk_workshop_category | 19 | Using index condition; Using where |
| PRIMARY | b | ALL | — | 8 | Using where; Not exists; Using join buffer (hash join) |
| PRIMARY | i | eq_ref | PRIMARY | 1 | — |
| DEPENDENT SUBQUERY | r | ref | fk_reviews_workshop | 9 | Using index |
| DEPENDENT SUBQUERY | r | ref | fk_reviews_workshop | 9 | — |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where; Using filesort |
| DEPENDENT SUBQUERY | e | ref | fk_enrolls_in_session | 8 | Using where |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where |

#### Keyword and category

| Select type | Table | Access | Key | Rows | Extra |
| --- | --- | --- | --- | ---: | --- |
| PRIMARY | c | const | PRIMARY | 1 | Using temporary; Using filesort |
| PRIMARY | w | ref | fk_workshop_category | 19 | Using index condition; Using where |
| PRIMARY | b | ref | fk_workshop_ban_workshop | 8 | Using where; Not exists |
| PRIMARY | i | eq_ref | PRIMARY | 1 | — |
| PRIMARY | r | ref | fk_reviews_workshop | 9 | — |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where; Using filesort |
| DEPENDENT SUBQUERY | e | ref | fk_enrolls_in_session | 8 | Using where |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where; Using filesort |
| DEPENDENT SUBQUERY | s | ref | fk_workshop_session_workshop | 2 | Using where |
