"""Service layer: business rules and SQL.

Every function takes an open psycopg connection as its first argument and
never commits. The caller (the CLI, a future UI, or a test) decides whether to
commit or roll back, so a multi-step action is all-or-nothing.
"""
