# NFR-06: Database Rebuild From Scratch (< 30 Seconds)

**Requirement (NFR-06):** The database must be rebuildable from scratch (dropping all tables, recreating the schema in foreign-key order, and loading deterministic seed data) in under **30 seconds**.

**Status:** PASS  
**Measured at:** 2026-12-20 09:02 UTC  
**Environment:** MySQL `8.0.46` (Docker `hwm-mysql`), Python `3.13.1`, `macOS-26.7.3-arm64-arm-64bit-Mach-O`

## How to reproduce

```bash
# Rebuild and seed (1x)
python -m scripts.init_db --seed

# Rebuild and seed (10x)
python -m scripts.init_db --seed --scale 10

# Run the full NFR-06 verification and regenerate this report
python -m scripts.verify_rebuild --runs 5 --report docs/rebuild/nfr-06.md
```

To also reset the MySQL Docker volume completely from zero:

```bash
docker compose down -v && docker compose up -d
python -m scripts.init_db --seed
```

## Timing Summary

| Dataset | Runs | Total Rows | Avg Drop (s) | Avg Schema (s) | Avg Seed (s) | Min Total (s) | Median Total (s) | Max Total (s) | Target | Result |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1x seed | 5 | 6,508 | 0.050 | 0.088 | 0.270 | 0.390 | 0.403 | 0.452 | < 30 s | PASS |
| 10x seed | 5 | 64,874 | 0.072 | 0.123 | 2.209 | 2.243 | 2.399 | 2.557 | < 30 s | PASS |

## Schema & Integrity Verification

- **Base tables created:** `11 / 11` (all tables in `TABLE_ORDER`)
- **Foreign key constraints:** `18`
- **Check constraints:** `14`
- **Deterministic 1x rebuilds:** `PASS` (identical row counts across all 5 runs)
- **Deterministic 10x rebuilds:** `PASS` (identical row counts across all 5 runs)
- **Flask `/health` check after 1x rebuild:** `PASS` — HTTP 200 OK (all 11 table row counts match)

## Seeded Row Counts per Table

| Table | 1x Rows | 10x Rows |
|---|---:|---:|
| `Admin` | 3 | 3 |
| `Student` | 500 | 5,000 |
| `Instructor` | 60 | 600 |
| `Category` | 12 | 12 |
| `Workshop` | 200 | 2,000 |
| `WorkshopSession` | 510 | 5,029 |
| `EnrollsIn` | 3,000 | 30,000 |
| `Reviews` | 1,200 | 12,000 |
| `Wishlists` | 1,000 | 10,000 |
| `UserBan` | 15 | 150 |
| `WorkshopBan` | 8 | 80 |
| **Total** | **6,508** | **64,874** |
