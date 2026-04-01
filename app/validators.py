import re

EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
PHONE_RE = re.compile(r"^\+?\d[\d\s\-]{6,30}$")
VALID_USER_TYPES = {1, 2, 3, 7}


def _check_required(value, col, errors):
    if value is None or str(value).strip() == "":
        errors.append({"column": col, "reason": "Required field is empty"})
        return False
    return True


def _check_max_len(value, col, max_len, errors):
    if value and len(str(value)) > max_len:
        errors.append({"column": col, "reason": f"Exceeds max length of {max_len}"})
        return False
    return True


def validate_store_row(row):
    errors = []
    s = lambda v: str(v).strip() if v is not None and str(v).strip() != "" and str(v).strip().lower() != "nan" else ""

    store_id = s(row.get("store_id"))
    name = s(row.get("name"))
    title = s(row.get("title"))

    if not store_id:
        errors.append({"column": "store_id", "reason": "Required field is empty"})
    else:
        _check_max_len(store_id, "store_id", 255, errors)

    if not name:
        errors.append({"column": "name", "reason": "Required field is empty"})
    else:
        _check_max_len(name, "name", 255, errors)

    if not title:
        errors.append({"column": "title", "reason": "Required field is empty"})
    else:
        _check_max_len(title, "title", 255, errors)

    _check_max_len(s(row.get("store_external_id")), "store_external_id", 255, errors)

    lat = s(row.get("latitude"))
    lon = s(row.get("longitude"))
    if lat:
        try:
            lat_f = float(lat)
            if not (-90 <= lat_f <= 90):
                errors.append({"column": "latitude", "reason": "Must be between -90 and 90"})
        except ValueError:
            errors.append({"column": "latitude", "reason": "Invalid float value"})
    if lon:
        try:
            lon_f = float(lon)
            if not (-180 <= lon_f <= 180):
                errors.append({"column": "longitude", "reason": "Must be between -180 and 180"})
        except ValueError:
            errors.append({"column": "longitude", "reason": "Invalid float value"})

    return errors


def validate_user_row(row):
    errors = []
    s = lambda v: str(v).strip() if v is not None and str(v).strip() != "" and str(v).strip().lower() != "nan" else ""

    username = s(row.get("username"))
    email = s(row.get("email"))

    if not username:
        errors.append({"column": "username", "reason": "Required field is empty"})
    else:
        _check_max_len(username, "username", 150, errors)

    if not email:
        errors.append({"column": "email", "reason": "Required field is empty"})
    elif not EMAIL_RE.match(email):
        errors.append({"column": "email", "reason": "Invalid email format"})
    else:
        _check_max_len(email, "email", 254, errors)

    user_type = s(row.get("user_type"))
    if user_type:
        try:
            ut = int(float(user_type))
            if ut not in VALID_USER_TYPES:
                errors.append({"column": "user_type", "reason": f"Must be one of {sorted(VALID_USER_TYPES)}"})
        except (ValueError, TypeError):
            errors.append({"column": "user_type", "reason": "Must be an integer"})

    phone = s(row.get("phone_number"))
    if phone:
        if not PHONE_RE.match(phone):
            errors.append({"column": "phone_number", "reason": "Invalid phone format"})
        _check_max_len(phone, "phone_number", 32, errors)

    _check_max_len(s(row.get("first_name")), "first_name", 150, errors)
    _check_max_len(s(row.get("last_name")), "last_name", 150, errors)

    return errors


def validate_mapping_row(row):
    errors = []
    s = lambda v: str(v).strip() if v is not None and str(v).strip() != "" and str(v).strip().lower() != "nan" else ""

    if not s(row.get("username")):
        errors.append({"column": "username", "reason": "Required field is empty"})
    if not s(row.get("store_id")):
        errors.append({"column": "store_id", "reason": "Required field is empty"})

    date_str = s(row.get("date"))
    if date_str:
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
            errors.append({"column": "date", "reason": "Invalid date format, expected YYYY-MM-DD"})

    return errors
