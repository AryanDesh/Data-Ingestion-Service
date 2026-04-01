import time
from datetime import date as date_type

import pandas as pd
from sqlalchemy import text

from app import db
from app.models import (
    LOOKUP_MODELS, Store, User, PermanentJourneyPlan,
)
from app.validators import validate_store_row, validate_user_row, validate_mapping_row

CHUNK_SIZE = 5000


def _clean(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val).strip()


def _normalize_lookup(val):
    v = _clean(val)
    return v.strip().title() if v else ""


class LookupCache:
    def __init__(self):
        self.caches = {}

    def load(self):
        for field, model in LOOKUP_MODELS.items():
            rows = db.session.query(model).all()
            self.caches[field] = {r.name: r.id for r in rows}

    def get_or_create(self, field, raw_value):
        normalized = _normalize_lookup(raw_value)
        if not normalized:
            return None
        cache = self.caches.setdefault(field, {})
        if normalized in cache:
            return cache[normalized]
        model = LOOKUP_MODELS[field]
        obj = model(name=normalized)
        db.session.add(obj)
        db.session.flush()
        cache[normalized] = obj.id
        return obj.id


def ingest_stores(file_path):
    start = time.time()
    errors = []
    total = 0
    success = 0
    seen_store_ids = set()
    existing_store_ids = {r[0] for r in db.session.query(Store.store_id).all()}

    lookup = LookupCache()
    lookup.load()

    chunks = pd.read_csv(file_path, chunksize=CHUNK_SIZE, dtype=str, keep_default_na=False)
    for chunk in chunks:
        valid_rows = []
        for idx, row in chunk.iterrows():
            total += 1
            row_num = total + 1
            row_dict = row.to_dict()
            row_errors = validate_store_row(row_dict)

            store_id = _clean(row_dict.get("store_id"))

            if store_id:
                if store_id in seen_store_ids or store_id in existing_store_ids:
                    row_errors.append({"column": "store_id", "reason": f"Duplicate store_id: {store_id}"})

            if row_errors:
                for e in row_errors:
                    errors.append({"row": row_num, **e})
                continue

            seen_store_ids.add(store_id)

            lat = _clean(row_dict.get("latitude"))
            lon = _clean(row_dict.get("longitude"))

            valid_rows.append({
                "store_id": store_id,
                "store_external_id": _clean(row_dict.get("store_external_id")),
                "name": _clean(row_dict.get("name")),
                "title": _clean(row_dict.get("title")),
                "store_brand_id": lookup.get_or_create("store_brand", row_dict.get("store_brand")),
                "store_type_id": lookup.get_or_create("store_type", row_dict.get("store_type")),
                "city_id": lookup.get_or_create("city", row_dict.get("city")),
                "state_id": lookup.get_or_create("state", row_dict.get("state")),
                "country_id": lookup.get_or_create("country", row_dict.get("country")),
                "region_id": lookup.get_or_create("region", row_dict.get("region")),
                "latitude": float(lat) if lat else 0.0,
                "longitude": float(lon) if lon else 0.0,
                "is_active": True,
            })

        if valid_rows:
            db.session.bulk_insert_mappings(Store, valid_rows)
            db.session.commit()
            success += len(valid_rows)

    elapsed = round(time.time() - start, 2)
    return {
        "status": "completed",
        "total_rows": total,
        "successful": success,
        "failed": total - success,
        "time_taken_seconds": elapsed,
        "errors": errors,
    }


def ingest_users(file_path):
    start = time.time()
    errors = []
    total = 0
    success = 0
    seen_usernames = set()
    existing_usernames = {r[0] for r in db.session.query(User.username).all()}

    all_data = pd.read_csv(file_path, dtype=str, keep_default_na=False)
    file_usernames = set(all_data["username"].str.strip())

    chunks = pd.read_csv(file_path, chunksize=CHUNK_SIZE, dtype=str, keep_default_na=False)
    deferred_supervisors = []

    for chunk in chunks:
        valid_rows = []
        for idx, row in chunk.iterrows():
            total += 1
            row_num = total + 1
            row_dict = row.to_dict()
            row_errors = validate_user_row(row_dict)

            username = _clean(row_dict.get("username"))
            if username:
                if username in seen_usernames or username in existing_usernames:
                    row_errors.append({"column": "username", "reason": f"Duplicate username: {username}"})

            supervisor = _clean(row_dict.get("supervisor_username"))
            if supervisor:
                if supervisor not in file_usernames and supervisor not in existing_usernames:
                    row_errors.append({
                        "column": "supervisor_username",
                        "reason": f"Supervisor not found: {supervisor}"
                    })

            if row_errors:
                for e in row_errors:
                    errors.append({"row": row_num, **e})
                continue

            seen_usernames.add(username)

            user_type_raw = _clean(row_dict.get("user_type"))
            is_active_raw = _clean(row_dict.get("is_active"))

            valid_rows.append({
                "username": username,
                "first_name": _clean(row_dict.get("first_name")),
                "last_name": _clean(row_dict.get("last_name")),
                "email": _clean(row_dict.get("email")),
                "user_type": int(float(user_type_raw)) if user_type_raw else 1,
                "phone_number": _clean(row_dict.get("phone_number")),
                "is_active": is_active_raw.lower() != "false" if is_active_raw else True,
            })
            if supervisor:
                deferred_supervisors.append((username, supervisor))

        if valid_rows:
            db.session.bulk_insert_mappings(User, valid_rows)
            db.session.commit()
            success += len(valid_rows)

    if deferred_supervisors:
        username_to_id = {r[0]: r[1] for r in db.session.query(User.username, User.id).all()}
        for username, supervisor in deferred_supervisors:
            if username in username_to_id and supervisor in username_to_id:
                db.session.execute(
                    text("UPDATE users SET supervisor_id = :sup_id WHERE username = :uname"),
                    {"sup_id": username_to_id[supervisor], "uname": username}
                )
        db.session.commit()

    elapsed = round(time.time() - start, 2)
    return {
        "status": "completed",
        "total_rows": total,
        "successful": success,
        "failed": total - success,
        "time_taken_seconds": elapsed,
        "errors": errors,
    }


def ingest_mapping(file_path):
    start = time.time()
    errors = []
    total = 0
    success = 0

    username_to_id = {r[0]: r[1] for r in db.session.query(User.username, User.id).all()}
    storeid_to_pk = {r[0]: r[1] for r in db.session.query(Store.store_id, Store.id).all()}
    seen_combos = set()
    existing_combos = set()
    for r in db.session.query(
        PermanentJourneyPlan.user_id, PermanentJourneyPlan.store_id, PermanentJourneyPlan.date
    ).all():
        existing_combos.add((r[0], r[1], r[2]))

    chunks = pd.read_csv(file_path, chunksize=CHUNK_SIZE, dtype=str, keep_default_na=False)
    for chunk in chunks:
        valid_rows = []
        for idx, row in chunk.iterrows():
            total += 1
            row_num = total + 1
            row_dict = row.to_dict()
            row_errors = validate_mapping_row(row_dict)

            username = _clean(row_dict.get("username"))
            store_id = _clean(row_dict.get("store_id"))
            date_str = _clean(row_dict.get("date"))

            if username and username not in username_to_id:
                row_errors.append({"column": "username", "reason": f"User not found: {username}"})
            if store_id and store_id not in storeid_to_pk:
                row_errors.append({"column": "store_id", "reason": f"Store not found: {store_id}"})

            user_pk = username_to_id.get(username)
            store_pk = storeid_to_pk.get(store_id)
            parsed_date = None
            if date_str and not any(e["column"] == "date" for e in row_errors):
                try:
                    parts = date_str.split("-")
                    parsed_date = date_type(int(parts[0]), int(parts[1]), int(parts[2]))
                except (ValueError, IndexError):
                    row_errors.append({"column": "date", "reason": "Invalid date value"})

            if user_pk and store_pk and parsed_date is not None:
                combo = (user_pk, store_pk, parsed_date)
                if combo in seen_combos or combo in existing_combos:
                    row_errors.append({
                        "column": "user_id,store_id,date",
                        "reason": "Duplicate mapping"
                    })
                else:
                    seen_combos.add(combo)

            if row_errors:
                for e in row_errors:
                    errors.append({"row": row_num, **e})
                continue

            is_active_raw = _clean(row_dict.get("is_active"))
            valid_rows.append({
                "user_id": user_pk,
                "store_id": store_pk,
                "date": parsed_date,
                "is_active": is_active_raw.lower() != "false" if is_active_raw else True,
            })

        if valid_rows:
            db.session.bulk_insert_mappings(PermanentJourneyPlan, valid_rows)
            db.session.commit()
            success += len(valid_rows)

    elapsed = round(time.time() - start, 2)
    return {
        "status": "completed",
        "total_rows": total,
        "successful": success,
        "failed": total - success,
        "time_taken_seconds": elapsed,
        "errors": errors,
    }
