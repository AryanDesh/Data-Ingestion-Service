import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

SQLALCHEMY_DATABASE_URI = f"sqlite:///{os.path.join(BASE_DIR, 'data.db')}"
SQLALCHEMY_TRACK_MODIFICATIONS = False
SQLALCHEMY_ENGINE_OPTIONS = {
    "connect_args": {"timeout": 30},
}
CHUNK_SIZE = 5000
MAX_CONTENT_LENGTH = 1000 * 1024 * 1024
