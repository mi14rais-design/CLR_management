"""Role-to-page routing map for the CLR Portal."""
from types import SimpleNamespace

import streamlit as st
from streamlit.runtime.scriptrunner_utils.script_run_context import get_script_run_ctx

from student_portal.roles import admin, staff, student


def build_pages(specs):
    """Build Streamlit Page objects inside ScriptRunContext, or lightweight specs outside."""
    if get_script_run_ctx() is not None:
        return [st.Page(path, title=title, default=default) for path, title, default in specs]
    return [SimpleNamespace(page=path, title=title, default=default) for path, title, default in specs]


ROLE_SPECS = {
    "student": student.PAGE_SPECS,
    "staff": staff.PAGE_SPECS,
    "admin": admin.PAGE_SPECS,
}

ROLE_PAGES = {
    "student": student.PAGES,
    "staff": staff.PAGES,
    "admin": admin.PAGES,
}


def get_role_pages(role):
    """Return fresh st.Page objects for `role` during an active Streamlit run."""
    specs = ROLE_SPECS.get(role, ())
    return [st.Page(path, title=title, default=default) for path, title, default in specs]
