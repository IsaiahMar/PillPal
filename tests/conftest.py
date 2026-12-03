"""Shared pytest fixtures."""

import pytest

import main
import seed

# Tests erase and re-seed their database, so they must never touch a real MySQL database,
# even if .env sets DATABASE_URL. Every test uses a throwaway SQLite file instead.
main.app.config["DATABASE_URL"] = None


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A test client backed by a fresh, seeded database in a temporary folder."""
    monkeypatch.setitem(main.app.config, "DATABASE", str(tmp_path / "test.db"))
    main.app.config["TESTING"] = True
    seed.seed()
    return main.app.test_client()
