"""Tests for src/services/resource_service.py (written before the service)."""
import pytest

from src.errors import NotFoundError, ValidationError
from src.services import resource_service as rs


def test_create_and_get_resource(conn, ids):
    r = rs.create_resource(
        conn, name="TEST Pod", resource_type="study_room", department_id=ids["dept"],
        location="Floor 1", capacity=2,
    )
    got = rs.get_resource(conn, r["id"])
    assert got["name"] == "TEST Pod"
    assert got["is_active"] is True
    assert got["department_code"] == "TEST"


def test_create_trims_name_and_rejects_bad_values(conn, ids):
    assert rs.create_resource(
        conn, name="  TEST Trim ", resource_type="equipment", department_id=ids["dept"], capacity=1
    )["name"] == "TEST Trim"
    with pytest.raises(ValidationError, match="name"):
        rs.create_resource(conn, name="  ", resource_type="equipment", department_id=ids["dept"])
    with pytest.raises(ValidationError, match="type"):
        rs.create_resource(conn, name="TEST X", resource_type="games", department_id=ids["dept"])
    with pytest.raises(ValidationError, match="capacity"):
        rs.create_resource(
            conn, name="TEST Y", resource_type="equipment", department_id=ids["dept"], capacity=0
        )


def test_duplicate_name_is_a_validation_error(conn, ids):
    with pytest.raises(ValidationError, match="already exists"):
        rs.create_resource(
            conn, name="TEST Lab", resource_type="computer_lab", department_id=ids["dept"]
        )


def test_unknown_department_is_a_validation_error(conn):
    with pytest.raises(ValidationError, match="department"):
        rs.create_resource(conn, name="TEST Z", resource_type="equipment", department_id=-1)


def test_list_resources_filters_by_type_and_active(conn, ids):
    rs.set_active(conn, ids["lab"], False)
    labs = rs.list_resources(conn, resource_type="computer_lab")
    assert "TEST Lab" not in {r["name"] for r in labs}
    all_labs = rs.list_resources(conn, resource_type="computer_lab", active_only=False)
    assert "TEST Lab" in {r["name"] for r in all_labs}
    assert all(r["resource_type"] == "computer_lab" for r in all_labs)


def test_update_resource(conn, ids):
    r = rs.update_resource(conn, ids["room"], location="New Building", capacity=8)
    assert (r["location"], r["capacity"]) == ("New Building", 8)
    assert r["name"] == "TEST Study Room"


def test_update_rejects_bad_capacity(conn, ids):
    with pytest.raises(ValidationError, match="capacity"):
        rs.update_resource(conn, ids["room"], capacity=-3)


def test_retire_and_restore_resource(conn, ids):
    assert rs.set_active(conn, ids["room"], False)["is_active"] is False
    assert rs.set_active(conn, ids["room"], True)["is_active"] is True


def test_missing_resource_raises_not_found(conn):
    with pytest.raises(NotFoundError):
        rs.get_resource(conn, -1)
    with pytest.raises(NotFoundError):
        rs.update_resource(conn, -1, capacity=2)
