"""Admin portal pages."""
from pathlib import Path
from types import SimpleNamespace

import streamlit as st
from streamlit.runtime.scriptrunner_utils.script_run_context import get_script_run_ctx

_VIEWS = Path(__file__).resolve().parent.parent / "views"

PAGE_SPECS = (
    (str(_VIEWS / "home.py"), "Portal home", True),
    (str(_VIEWS / "my_bookings.py"), "My bookings", False),
    (str(_VIEWS / "availability.py"), "Find availability", False),
    (str(_VIEWS / "my_activity.py"), "My activity", False),
    (str(_VIEWS / "students.py"), "Students", False),
    (str(_VIEWS / "approvals.py"), "Approvals", False),
)

PAGES = (
    [st.Page(p, title=t, default=d) for p, t, d in PAGE_SPECS]
    if get_script_run_ctx() is not None
    else [SimpleNamespace(page=p, title=t, default=d) for p, t, d in PAGE_SPECS]
)
