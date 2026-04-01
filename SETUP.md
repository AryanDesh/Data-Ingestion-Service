# Setup Guide

## Prerequisites

- Python 3.9+

## Installation

```bash
# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## Running the Server

```bash
python run.py
```

Server starts at `http://localhost:8000`

## Uploading Files

Upload in this order — mapping depends on stores and users existing first.

**Step 1: Stores**
```bash
curl -F "file=@data/stores_master.csv" http://localhost:8000/upload/stores
```

**Step 2: Users**
```bash
curl -F "file=@data/users_master.csv" http://localhost:8000/upload/users
```

**Step 3: Store-User Mapping**
```bash
curl -F "file=@data/store_user_mapping.csv" http://localhost:8000/upload/mapping
```

**Step 4: 500K Performance Test**
```bash
curl -F "file=@data/stores_master_500k.csv" http://localhost:8000/upload/stores
```

Each endpoint returns a JSON response with success/failure counts and detailed error report.

## Project Structure

```
├── run.py                 # Entry point
├── config.py              # DB and app configuration
├── requirements.txt       # Python dependencies
├── APPROACH.md            # Written approach and performance evidence
├── data/                  # CSV test files
│   ├── stores_master.csv
│   ├── users_master.csv
│   ├── store_user_mapping.csv
│   └── stores_master_500k.csv
└── app/
    ├── __init__.py        # Flask app factory
    ├── models.py          # SQLAlchemy models (9 tables)
    ├── validators.py      # Row-level validation per file type
    ├── ingestion.py       # Chunked ingestion engine
    └── routes.py          # Upload endpoints
```

## Resetting the Database

Delete `data.db` from the project root and restart the server:

```bash
rm -f data.db data.db-wal data.db-shm
python run.py
```

A fresh database is created automatically on startup.
