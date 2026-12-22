"""Connections to Postgres, using DATABASE_URL from the .env file."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


# Neon puts a pooler between us and the database, which hands the same database
# connection to different callers. Prepared statements left behind by one caller
# can clash with the next, so they are switched off.
CONNECTION_OPTIONS = {"prepare_threshold": None}


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is missing. Copy .env.example to .env and fill it in.")
    return url


def connect() -> psycopg.Connection:
    """One plain connection, for scripts such as seed.py."""
    return psycopg.connect(database_url(), **CONNECTION_OPTIONS)


@lru_cache(maxsize=1)
def get_pool() -> ConnectionPool:
    """A small set of open connections that web requests share.

    Opening a connection is slow, so requests borrow one and give it back.
    """
    return ConnectionPool(
        database_url(),
        min_size=0,  # keep nothing open when idle, so the free database can sleep
        max_size=5,
        max_idle=60,
        # Neon closes idle connections, so test each one before lending it out.
        check=ConnectionPool.check_connection,
        kwargs={"row_factory": dict_row, **CONNECTION_OPTIONS},
        open=True,
    )


@contextmanager
def transaction() -> Iterator[psycopg.Connection]:
    """Everything inside this block is saved together, or not at all if it fails."""
    with get_pool().connection() as conn:
        yield conn
