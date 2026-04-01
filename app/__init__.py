from flask import Flask
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def create_app():
    app = Flask(__name__)
    app.config.from_pyfile("../config.py")

    db.init_app(app)

    from app.routes import bp
    app.register_blueprint(bp)

    with app.app_context():
        from app import models  # noqa: F401
        db.create_all()
        db.session.execute(db.text("PRAGMA journal_mode=WAL"))
        db.session.execute(db.text("PRAGMA synchronous=NORMAL"))
        db.session.commit()

    return app
