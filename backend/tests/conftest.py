"""Test setup.

Tests run in their own database, twiggy_test, on the same Postgres server.
They never touch the real twiggy data.
"""

import os
import threading
import time
import uuid
from contextlib import contextmanager

import psycopg
import pytest
import uvicorn
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

import db

# Several test runs can go side by side if each has its own database name.
TEST_DATABASE = os.environ.get("TEST_DATABASE", "twiggy_test")


def _prepare_test_database() -> str:
    real_url = db.database_url()
    if conninfo_to_dict(real_url).get("dbname") == TEST_DATABASE:
        raise SystemExit("DATABASE_URL must point to your real database, not the test one.")
    with psycopg.connect(real_url, autocommit=True) as conn:
        found = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DATABASE,))
        if found.fetchone() is None:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DATABASE)))
    return make_conninfo(real_url, dbname=TEST_DATABASE)


# This runs before any test, and before the app opens its connection pool.
os.environ["DATABASE_URL"] = _prepare_test_database()

from fastapi.testclient import TestClient  # noqa: E402

import seed  # noqa: E402
from main import app  # noqa: E402


@contextmanager
def serve(asgi_app):
    server = uvicorn.Server(uvicorn.Config(asgi_app, port=0, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        assert thread.is_alive(), "The server failed to start."
        time.sleep(0.05)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


@pytest.fixture(scope="session", autouse=True)
def clean_database():
    seed.main()
    with db.connect() as conn:
        conn.execute("TRUNCATE users, login_failures CASCADE")
    yield
    db.get_pool().close()


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


@pytest.fixture(scope="session")
def base_url():
    """Runs the real server on a free port."""
    with serve(app) as url:
        yield url


@pytest.fixture
def new_user(client):
    """Signs up a fresh user and returns their email, password and login header."""

    def create(**profile) -> dict:
        email = f"user-{uuid.uuid4().hex[:12]}@example.com"
        body = {"email": email, "password": "correct-horse", "diet": "veg", "city": "Pune"}
        response = client.post("/api/auth/signup", json=body | profile)
        assert response.status_code == 201, response.text
        return {
            "email": email,
            "password": "correct-horse",
            "headers": {"Authorization": f"Bearer {response.json()['token']}"},
        }

    return create
