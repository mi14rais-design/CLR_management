"""Settings shared by the CLI, the dashboard and the tests.

DATABASE_URL, SECRET_KEY and ANALYTICS_URL live in the .env file in the
project folder; the .env file is never committed.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

DEFAULT_DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/clr"
# Where the analytics dashboard runs:
#   streamlit run src/dashboard/app.py --server.port 8502
DEFAULT_ANALYTICS_URL = "http://localhost:8502"


def load_env():
    """Read .env from the folder the command runs in. Values already set in
    the environment win, so a test or a shell can override them."""
    load_dotenv(Path(os.getcwd()) / ".env")


def database_url():
    load_env()
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def analytics_url():
    """The analytics dashboard's address, for the link in the CLR Portal."""
    load_env()
    return os.environ.get("ANALYTICS_URL", DEFAULT_ANALYTICS_URL)
