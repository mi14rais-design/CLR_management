"""BookMySpace: too many attendees must be refused, never quietly changed.

The attendee boxes used to have max_value=capacity. Streamlit then shows a
warning for a bigger number but submits the last valid value instead, so
"Confirm booking" booked a number the user never chose. Now the number typed
is the number submitted, the booking service refuses it, and nothing is saved.
All data is rolled back (see conftest.py).
"""
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.services import booking_service as bs

APP = str(Path(__file__).parent.parent / "student_portal" / "app.py")
DAY = date.today() + timedelta(days=8)
TOO_MANY = "holds at most 6 people (7 requested)"   # the TEST study room holds 6


@pytest.fixture
def portal_conn(conn, monkeypatch):
    monkeypatch.setattr("student_portal.db.get_connection", lambda: conn)
    monkeypatch.setattr("student_portal.db.commit", lambda _c: None)
    monkeypatch.setattr("student_portal.db.rollback", lambda _c: None)
    return conn


@pytest.fixture
def student(ids):
    return {"id": ids["student"], "role": "student", "full_name": "Test Student"}


def open_availability(user):
    app = AppTest.from_file(APP, default_timeout=30)
    app.session_state["user"] = user
    app.run()
    app.switch_page("views/availability.py").run()
    app.date_input(key="avail_date").set_value(DAY)
    app.time_input(key="avail_start").set_value(time(10, 0))
    app.time_input(key="avail_end").set_value(time(11, 0))
    return app.run()


def errors(app):
    return "\n".join(e.value for e in app.error)


def test_booking_form_refuses_more_people_than_capacity(portal_conn, ids, student):
    app = open_availability(student)
    app.button(key=f"book_avail_{ids['room']}").click().run()
    app.number_input(key="new_attendees").set_value(7)
    app.button(key=f"FormSubmitter:book_form_{ids['room']}-Confirm booking").click().run()

    assert not app.exception
    assert TOO_MANY in errors(app)
    assert bs.list_bookings(portal_conn, user_id=ids["student"]) == []


def test_waiting_list_form_refuses_more_people_than_capacity(portal_conn, ids, student):
    bs.create_booking(portal_conn, user_id=ids["staff"], resource_id=ids["room"],
                      start_at=datetime.combine(DAY, time(10, 0)), end_at=datetime.combine(DAY, time(11, 0)))
    app = open_availability(student)
    app.button(key=f"wait_avail_{ids['room']}").click().run()
    app.number_input(key="wait_attendees").set_value(7)
    app.button(key=f"FormSubmitter:wait_form_{ids['room']}-Join waiting list").click().run()

    assert not app.exception
    assert TOO_MANY in errors(app)
    assert bs.list_waitlist(portal_conn, user_id=ids["student"]) == []


def test_edit_form_refuses_more_people_than_capacity(portal_conn, ids, student):
    booking = bs.create_booking(portal_conn, user_id=ids["student"], resource_id=ids["room"],
                                start_at=datetime.combine(DAY, time(10, 0)),
                                end_at=datetime.combine(DAY, time(11, 0)), attendees=2)
    app = AppTest.from_file(APP, default_timeout=30)
    app.session_state["user"] = student
    app.run()
    app.switch_page("views/my_bookings.py").run()
    app.button(key=f"edit_btn_{booking['id']}").click().run()
    app.number_input(key="edit_attendees").set_value(7)
    app.button(key=f"FormSubmitter:edit_form_{booking['id']}-Save changes").click().run()

    assert not app.exception
    assert TOO_MANY in errors(app)
    assert bs.get_booking(portal_conn, booking["id"])["attendees"] == 2   # unchanged


def test_zero_attendees_is_refused_too(portal_conn, ids, student):
    app = open_availability(student)
    app.button(key=f"book_avail_{ids['room']}").click().run()
    app.number_input(key="new_attendees").set_value(0)
    app.button(key=f"FormSubmitter:book_form_{ids['room']}-Confirm booking").click().run()

    assert "at least 1 attendee" in errors(app)
    assert bs.list_bookings(portal_conn, user_id=ids["student"]) == []
