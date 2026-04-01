import os
import tempfile
from flask import Blueprint, request, jsonify
from app.ingestion import ingest_stores, ingest_users, ingest_mapping

bp = Blueprint("upload", __name__)


def _save_upload():
    if "file" not in request.files:
        return None, jsonify({"error": "No file provided"}), 400
    f = request.files["file"]
    if not f.filename.endswith(".csv"):
        return None, jsonify({"error": "File must be a CSV"}), 400
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv")
    f.save(tmp)
    tmp.close()
    return tmp.name, None, None


@bp.route("/upload/stores", methods=["POST"])
def upload_stores():
    path, err, code = _save_upload()
    if err:
        return err, code
    try:
        result = ingest_stores(path)
    finally:
        os.unlink(path)
    return jsonify(result)


@bp.route("/upload/users", methods=["POST"])
def upload_users():
    path, err, code = _save_upload()
    if err:
        return err, code
    try:
        result = ingest_users(path)
    finally:
        os.unlink(path)
    return jsonify(result)


@bp.route("/upload/mapping", methods=["POST"])
def upload_mapping():
    path, err, code = _save_upload()
    if err:
        return err, code
    try:
        result = ingest_mapping(path)
    finally:
        os.unlink(path)
    return jsonify(result)
