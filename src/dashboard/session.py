"""Who is logged in to the dashboard?

current_user() is the ONE place the dashboard learns the user. Today it reads
the signed login session the CLI creates (`python -m src.cli login <id>`).
When a login page is added, change only this function (e.g. read
st.session_state["user"] set by that page); nothing else needs to change.
"""
import os

from dotenv import load_dotenv

from src import cli
from src.dashboard import db
from src.errors import AuthenticationError, NotFoundError
from src.services import auth_service


def current_user():
    """The logged-in user (no password hash), or None if not logged in."""
    load_dotenv(os.path.join(os.getcwd(), ".env"))  # same SECRET_KEY as the CLI signs with
    try:
        user_id = cli.session_user_id()
        with db.connect() as conn:
            return auth_service.get_user(conn, user_id)
    except (AuthenticationError, NotFoundError):
        return None
