"""Application factory for the CLR booking system."""
import os

from flask import Flask

DEFAULT_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/clr"


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev"),
        # Set DATABASE_URL in a .env file (see .env.example); never commit real passwords.
        DATABASE_URL=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
    )

    if test_config is None:
        app.config.from_pyfile("config.py", silent=True)
    else:
        app.config.from_mapping(test_config)

    os.makedirs(app.instance_path, exist_ok=True)

    from . import db

    db.init_app(app)

    return app
