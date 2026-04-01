# Data Ingestion Service — Written Approach

## High-Level Approach

Built a Flask REST API with 3 endpoints (`/upload/stores`, `/upload/users`, `/upload/mapping`) that accept CSV uploads via multipart form data. Each endpoint saves the file to disk, streams it through a chunked ingestion pipeline (validate -> resolve lookups -> bulk insert), and returns a JSON report with row-level error details.

**Stack:** Flask + SQLAlchemy + SQLite + Pandas  
**Structure:** Separated into models, validators, ingestion engine, and routes — not one giant file.

## Validation Strategy

Every row is validated before it touches the database:

- **Required fields:** store_id, name, title (stores); username, email (users); username, store_id (mapping)
- **Format checks:** email regex, phone regex, date format (YYYY-MM-DD)
- **Type checks:** latitude/longitude as floats within valid ranges, user_type must be in {1, 2, 3, 7}
- **Length limits:** enforced per the schema (e.g., VARCHAR(255), VARCHAR(150))
- **Uniqueness:** tracked both within the file (in-memory set) and against existing DB records
- **Foreign keys:** mapping file checks that username exists in users table and store_id exists in stores table
- **Data normalization:** lookup values (city, state, brand, etc.) are stripped of whitespace and title-cased before get-or-create, so "mumbai", "  MUMBAI", and "Mumbai" all resolve to the same record

## Performance Strategy for 500K Rows

**Chunked batch processing** — the file is never loaded entirely into memory:

1. `pandas.read_csv(chunksize=5000)` streams 5000 rows at a time
2. Each chunk is validated row-by-row, collecting errors
3. Lookup values (city, state, brand, etc.) are resolved via an **in-memory cache** — a dict of `{name: id}` pre-loaded at the start. New entries are added on the fly. This avoids repeated DB queries.
4. Valid rows are inserted via `bulk_insert_mappings()` — one INSERT statement per chunk, not per row
5. Commit happens per chunk — balances speed (not per-row) and failure recovery (not per-file)
6. SQLite WAL journal mode enabled for better concurrent write performance

**Why sync, not async?** SQLite doesn't benefit from async I/O. The bottleneck is DB writes, and batching already solves that. Adding async would add complexity without measurable gain for this workload.

## Failure Policy: Skip Bad Rows

**Decision:** Skip invalid rows, ingest the rest.

**Why:** For a retail platform uploading 500K rows of store data, rejecting the entire file because of a handful of bad rows is impractical. The operations team would have to fix every single error before any data gets ingested. Skipping bad rows lets valid data flow through immediately, while the detailed error report (row number, column, reason) tells them exactly what to fix for the next upload.

## Tradeoffs Considered

| Decision | Alternatives Considered | Why I chose this |
|----------|------------------------|------------------|
| **SQLite** | PostgreSQL, MySQL | Zero setup, no external dependencies, easy to demo and test. The schema uses standard SQL — switching to Postgres is just a config change (`SQLALCHEMY_DATABASE_URI`). For production with concurrent users, Postgres would be the right call. |
| **Flask** | FastAPI, Django | Lightweight and familiar. FastAPI would give async + auto docs but adds complexity for a sync SQLite workload. Django's ORM is heavier than needed — SQLAlchemy gives more control over bulk operations. |
| **Pandas for CSV parsing** | Python csv module, manual line-by-line | Pandas `read_csv(chunksize=N)` gives chunked streaming out of the box with dtype control. The csv module would need manual chunking logic. Tradeoff: pandas is a heavier dependency, but it pays off for the 500K file. |
| **Sync chunked processing** | Celery async queue, threading, asyncio | Simpler for the scope. Async makes sense when you need to return 202 and poll for status, but 17s of sync processing is acceptable. Celery would need Redis/RabbitMQ — overkill here. Threading won't help since SQLite has a single-writer lock. |
| **Chunk size 5000** | Smaller (100) or larger (50000) | 5000 balances memory usage, commit frequency, and bulk insert efficiency. Too small = too many commits and overhead. Too large = more memory and bigger rollback on failure. Tested and 5000 performed well. |
| **bulk_insert_mappings()** | Row-by-row session.add(), raw SQL COPY, executemany | Row-by-row `.add()` is ~10x slower due to per-row flush/commit. Raw SQL COPY isn't portable across DBs. `bulk_insert_mappings` hits the sweet spot — fast bulk inserts through the ORM without losing model awareness. |
| **In-memory lookup cache** | Query DB on every row, Redis cache | Querying the DB per-row for 500K rows would be catastrophically slow. Redis adds infra. A simple Python dict pre-loaded at ingestion start and updated on create is fast and sufficient for single-process use. |
| **Title-case normalization** | Exact match, lowercase, fuzzy matching | Prevents duplicates from inconsistent casing/whitespace ("mumbai" vs "MUMBAI"). Lowercase would work too but title-case looks cleaner in reports. Fuzzy matching (Levenshtein) is too aggressive — "New Delhi" and "New Dehli" are arguably different enough to flag manually. |
| **Skip bad rows** | Reject entire file, transactional rollback | More practical for large files — rejecting 500K rows over 8K errors wastes everyone's time. Error report gives full visibility so the team can fix and re-upload just the bad rows. Transactional rollback would also mean one bad row in chunk 99 undoes 490K good inserts. |
| **Save upload to temp file** | Read directly from memory (StringIO) | Large files (68MB for 500K rows) can cause issues when held entirely in memory as a string. Saving to disk first lets pandas stream from disk reliably and keeps memory usage constant regardless of file size. |

---

## Working Code

**API Endpoints:**

```
POST /upload/stores    — Upload stores_master.csv
POST /upload/users     — Upload users_master.csv
POST /upload/mapping   — Upload store_user_mapping.csv
```

**Test via curl:**
```bash
curl -F "file=@data/stores_master.csv" http://localhost:8000/upload/stores
curl -F "file=@data/users_master.csv" http://localhost:8000/upload/users
curl -F "file=@data/store_user_mapping.csv" http://localhost:8000/upload/mapping
```

**JSON Response — stores_master.csv (100 rows):**
```json
{
  "status": "completed",
  "total_rows": 100,
  "successful": 92,
  "failed": 8,
  "time_taken_seconds": 0.02,
  "errors": [
    {"row": 7, "column": "store_id", "reason": "Duplicate store_id: STR-0004"},
    {"row": 13, "column": "store_id", "reason": "Required field is empty"},
    {"row": 19, "column": "latitude", "reason": "Invalid float value"},
    {"row": 24, "column": "longitude", "reason": "Must be between -180 and 180"},
    {"row": 50, "column": "name", "reason": "Exceeds max length of 255"},
    {"row": 55, "column": "title", "reason": "Required field is empty"},
    {"row": 77, "column": "latitude", "reason": "Must be between -90 and 90"},
    {"row": 92, "column": "title", "reason": "Required field is empty"}
  ]
}
```

**JSON Response — users_master.csv (30 rows):**
```json
{
  "status": "completed",
  "total_rows": 30,
  "successful": 23,
  "failed": 7,
  "time_taken_seconds": 0.0,
  "errors": [
    {"row": 9, "column": "username", "reason": "Duplicate username: neha.sharma6"},
    {"row": 14, "column": "user_type", "reason": "Must be one of [1, 2, 3, 7]"},
    {"row": 18, "column": "phone_number", "reason": "Invalid phone format"},
    {"row": 20, "column": "supervisor_username", "reason": "Supervisor not found: anita.singh56"},
    {"row": 22, "column": "supervisor_username", "reason": "Supervisor not found: ghost.user42"},
    {"row": 26, "column": "username", "reason": "Required field is empty"},
    {"row": 29, "column": "email", "reason": "Invalid email format"}
  ]
}
```

**JSON Response — store_user_mapping.csv (150 rows):**
```json
{
  "status": "completed",
  "total_rows": 150,
  "successful": 95,
  "failed": 55,
  "time_taken_seconds": 0.01,
  "errors": [
    {"row": 3, "column": "username", "reason": "User not found: anita.singh56"},
    {"row": 5, "column": "username", "reason": "User not found: ajay.sharma79"},
    {"row": 11, "column": "username", "reason": "User not found: manoj.singh4"},
    {"row": 12, "column": "username", "reason": "User not found: nonexistent.user"},
    {"row": 13, "column": "username", "reason": "User not found: phantom.person"},
    {"row": 13, "column": "store_id", "reason": "Store not found: STR-0049"},
    {"row": 17, "column": "username", "reason": "User not found: arjun.kumar2"},
    {"row": 19, "column": "username", "reason": "User not found: manoj.singh4"},
    {"row": 22, "column": "username", "reason": "User not found: sanjay.reddy92"},
    {"row": 22, "column": "store_id", "reason": "Store not found: STR-9999"},
    {"row": 23, "column": "store_id", "reason": "Store not found: INVALID-STORE"},
    {"row": 25, "column": "username", "reason": "User not found: anita.singh56"},
    {"row": 25, "column": "store_id", "reason": "Store not found: STR-0006"},
    {"row": 30, "column": "store_id", "reason": "Store not found: STR-0049"},
    {"row": 31, "column": "username", "reason": "User not found: ajay.sharma79"},
    {"row": 32, "column": "date", "reason": "Invalid date format, expected YYYY-MM-DD"},
    {"row": 32, "column": "username", "reason": "User not found: arjun.kumar2"},
    {"row": 33, "column": "date", "reason": "Invalid date format, expected YYYY-MM-DD"},
    {"row": 34, "column": "store_id", "reason": "Store not found: STR-0091"},
    {"row": 35, "column": "store_id", "reason": "Store not found: STR-0054"},
    {"row": 39, "column": "username", "reason": "User not found: manoj.singh4"},
    {"row": 40, "column": "store_id", "reason": "Store not found: STR-0018"},
    {"row": 42, "column": "user_id,store_id,date", "reason": "Duplicate mapping"},
    {"row": 46, "column": "username", "reason": "User not found: ajay.sharma79"},
    {"row": 48, "column": "username", "reason": "User not found: ajay.sharma79"},
    {"row": 48, "column": "store_id", "reason": "Store not found: STR-0054"},
    {"row": 52, "column": "store_id", "reason": "Required field is empty"},
    {"row": 62, "column": "username", "reason": "Required field is empty"},
    {"row": 64, "column": "username", "reason": "User not found: sanjay.reddy92"},
    {"row": 66, "column": "store_id", "reason": "Store not found: STR-0091"},
    {"row": 69, "column": "username", "reason": "User not found: sanjay.reddy92"},
    {"row": 78, "column": "store_id", "reason": "Store not found: STR-0086"},
    {"row": 83, "column": "username", "reason": "User not found: anita.singh56"},
    {"row": 89, "column": "username", "reason": "User not found: manoj.singh4"},
    {"row": 94, "column": "username", "reason": "User not found: anita.singh56"},
    {"row": 94, "column": "store_id", "reason": "Store not found: STR-0086"},
    {"row": 95, "column": "username", "reason": "User not found: sanjay.reddy92"},
    {"row": 96, "column": "store_id", "reason": "Store not found: STR-0086"},
    {"row": 98, "column": "username", "reason": "User not found: arjun.kumar2"},
    {"row": 99, "column": "username", "reason": "User not found: sanjay.reddy92"},
    {"row": 103, "column": "store_id", "reason": "Store not found: STR-0091"},
    {"row": 104, "column": "username", "reason": "User not found: arjun.kumar2"},
    {"row": 109, "column": "username", "reason": "User not found: nikhil.kumar51"},
    {"row": 110, "column": "username", "reason": "User not found: manoj.singh4"},
    {"row": 112, "column": "username", "reason": "User not found: anita.singh56"},
    {"row": 116, "column": "store_id", "reason": "Store not found: STR-0086"},
    {"row": 117, "column": "username", "reason": "User not found: ajay.sharma79"},
    {"row": 120, "column": "store_id", "reason": "Store not found: STR-0054"},
    {"row": 121, "column": "username", "reason": "User not found: manoj.singh4"},
    {"row": 121, "column": "store_id", "reason": "Store not found: STR-0054"},
    {"row": 124, "column": "store_id", "reason": "Store not found: STR-0018"},
    {"row": 126, "column": "username", "reason": "User not found: nikhil.kumar51"},
    {"row": 126, "column": "store_id", "reason": "Store not found: STR-0023"},
    {"row": 127, "column": "username", "reason": "User not found: sanjay.reddy92"},
    {"row": 128, "column": "username", "reason": "User not found: nikhil.kumar51"},
    {"row": 129, "column": "store_id", "reason": "Store not found: STR-0012"},
    {"row": 130, "column": "username", "reason": "User not found: nikhil.kumar51"},
    {"row": 131, "column": "username", "reason": "User not found: arjun.kumar2"},
    {"row": 135, "column": "username", "reason": "User not found: anita.singh56"},
    {"row": 136, "column": "username", "reason": "User not found: manoj.singh4"},
    {"row": 141, "column": "store_id", "reason": "Store not found: STR-0054"},
    {"row": 142, "column": "store_id", "reason": "Store not found: STR-0054"},
    {"row": 144, "column": "store_id", "reason": "Store not found: STR-0054"}
  ]
}
```

**JSON Response — stores_master_500k.csv (500,000 rows):**
```json
{
  "status": "completed",
  "total_rows": 500000,
  "successful": 491449,
  "failed": 8551,
  "time_taken_seconds": 17.08,
  "errors": [
    {"row": 49, "column": "store_id", "reason": "Duplicate store_id: STR-0000026"},
    {"row": 83, "column": "title", "reason": "Required field is empty"},
    {"row": 84, "column": "latitude", "reason": "Invalid float value"},
    {"row": 283, "column": "name", "reason": "Exceeds max length of 255"},
    {"row": 335, "column": "latitude", "reason": "Invalid float value"},
    {"row": 743, "column": "longitude", "reason": "Must be between -180 and 180"}
  ]
}
```
*(8,551 total errors returned in actual API response — showing first few samples above. Error types: duplicate store_ids, empty titles, invalid lat/lon, names exceeding 255 chars.)*

---

## Performance Evidence

### All Files Summary

| File | Total Rows | Succeeded | Failed | Time |
|------|-----------|-----------|--------|------|
| stores_master.csv | 100 | 92 | 8 | 0.02s |
| users_master.csv | 30 | 23 | 7 | <0.01s |
| store_user_mapping.csv | 150 | 95 | 55 | 0.01s |
| **stores_master_500k.csv** | **500,000** | **491,449** | **8,551** | **17.08s** |

### 500K File Deep Dive

| Metric | Value |
|--------|-------|
| **Total rows** | 500,000 |
| **Rows succeeded** | 491,449 (98.3%) |
| **Rows failed** | 8,551 (1.7%) |
| **Total time** | 17.08 seconds |
| **Throughput** | ~29,000 rows/sec |
| **Method** | Sync chunked processing (5000 rows/chunk) + bulk insert + in-memory lookup cache |

**Error breakdown in 500K file:** duplicate store_ids, empty required fields (title), invalid lat/lon values, names exceeding 255 chars — all caught by the same validation pipeline used for the small files.

**What made it fast:**
- Chunked streaming (constant memory, never loads 500K rows at once)
- Bulk inserts per chunk (1 INSERT per 5000 rows, not 5000 individual INSERTs)
- In-memory lookup cache (0 DB queries for repeated city/state/brand lookups)
- SQLite WAL mode (reduces write contention)
