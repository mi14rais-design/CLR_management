"""Settings shared by the CLI, the dashboard and the tests.

DATABASE_URL and SECRET_KEY live in the .env file in the project folder
(copy .env.example); the .env file is never committed.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/clr"


def load_env():
    """Read .env from the folder the command runs in. Values already set in
    the environment win, so a test or a shell can override them."""
    load_dotenv(Path(os.getcwd()) / ".env")


def database_url():
    load_env()
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
