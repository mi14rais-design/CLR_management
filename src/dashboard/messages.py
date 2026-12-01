"""Messages shown by the dashboard shell (kept apart so tests can import them)."""
NOT_LOGGED_IN = "You are not logged in. Run `python -m src.cli login <id>` then reload."
NO_DASHBOARD = "There is no {role} dashboard yet. Use the CLI: `python -m src.cli --help`."
DB_UNAVAILABLE = "Cannot reach the database. Check that PostgreSQL is running and DATABASE_URL in .env is correct."
