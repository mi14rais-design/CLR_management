"""Resource management: list, view, create, update, retire.

Resources are never deleted (their booking history matters for reporting);
set_active(..., False) retires one instead.

Functions never commit: the caller commits or rolls back.
"""
from psycopg import errors as pg_errors

from src.constants import RESOURCE_TYPES
from src.errors import NotFoundError, ValidationError

RESOURCE_DETAIL_SQL = """
    SELECT r.*, d.code AS department_code, d.name AS department_name
    FROM resources r
    JOIN departments d ON d.id = r.department_id
"""

_EDITABLE = ("name", "resource_type", "department_id", "location", "capacity")


def _validate(name=None, resource_type=None, capacity=None, check_name=True):
    if check_name and (name is None or not name.strip()):
        raise ValidationError("A resource name is required.")
    if resource_type is not None and resource_type not in RESOURCE_TYPES:
        raise ValidationError(f"Unknown resource type: {resource_type}.")
    if capacity is not None and capacity < 1:
        raise ValidationError("The capacity must be at least 1.")


def _write(conn, sql, params):
    """Run a write in a savepoint and turn constraint errors into friendly ones."""
    conn.execute("SAVEPOINT resource_write")
    try:
        row = conn.execute(sql, params).fetchone()
    except pg_errors.UniqueViolation:
        conn.execute("ROLLBACK TO SAVEPOINT resource_write")
        raise ValidationError("A resource with that name already exists.") from None
    except pg_errors.ForeignKeyViolation:
        conn.execute("ROLLBACK TO SAVEPOINT resource_write")
        raise ValidationError("That department does not exist.") from None
    conn.execute("RELEASE SAVEPOINT resource_write")
    return row


def list_resources(conn, resource_type=None, active_only=True):
    if resource_type is not None and resource_type not in RESOURCE_TYPES:
        raise ValidationError(f"Unknown resource type: {resource_type}.")
    return conn.execute(
        RESOURCE_DETAIL_SQL
        + """
        WHERE (%s::resource_type IS NULL OR r.resource_type = %s::resource_type)
          AND (NOT %s OR r.is_active)
        ORDER BY r.resource_type, r.name
        """,
        (resource_type, resource_type, active_only),
    ).fetchall()


def get_resource(conn, resource_id):
    row = conn.execute(RESOURCE_DETAIL_SQL + " WHERE r.id = %s", (resource_id,)).fetchone()
    if row is None:
        raise NotFoundError("Resource not found.")
    return row


def create_resource(conn, *, name, resource_type, department_id, location=None, capacity=1):
    _validate(name, resource_type, capacity)
    row = _write(
        conn,
        """
        INSERT INTO resources (name, resource_type, department_id, location, capacity)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id
        """,
        (name.strip(), resource_type, department_id, (location or "").strip() or None, capacity),
    )
    return get_resource(conn, row["id"])


def update_resource(conn, resource_id, **changes):
    """Change any of: name, resource_type, department_id, location, capacity."""
    unknown = set(changes) - set(_EDITABLE)
    if unknown:
        raise ValidationError(f"Cannot change: {', '.join(sorted(unknown))}.")
    get_resource(conn, resource_id)  # raises NotFoundError
    _validate(
        changes.get("name"), changes.get("resource_type"), changes.get("capacity"),
        check_name="name" in changes,
    )
    if "name" in changes:
        changes["name"] = changes["name"].strip()
    if not changes:
        return get_resource(conn, resource_id)

    # Column names come from the fixed _EDITABLE list, never from user input.
    assignments = ", ".join(f"{col} = %({col})s" for col in changes)
    _write(
        conn,
        f"UPDATE resources SET {assignments} WHERE id = %(id)s RETURNING id",
        {**changes, "id": resource_id},
    )
    return get_resource(conn, resource_id)


def set_active(conn, resource_id, active):
    """Retire (False) or restore (True) a resource."""
    row = conn.execute(
        "UPDATE resources SET is_active = %s WHERE id = %s RETURNING id", (bool(active), resource_id)
    ).fetchone()
    if row is None:
        raise NotFoundError("Resource not found.")
    return get_resource(conn, resource_id)
