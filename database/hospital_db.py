import os
import sqlite3
from contextlib import contextmanager
from flask import g
from config import Config


def get_op_db_connection(db_path=None):
    """Create a new SQLite connection to the operational hospital database."""
    path = db_path or Config.OPERATIONAL_DATABASE_PATH
    conn = sqlite3.connect(path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 15000;")
    return conn


def get_op_db():
    """Return the per-request operational SQLite connection stored on Flask's g object."""
    if "op_db" not in g:
        g.op_db = get_op_db_connection()
    return g.op_db


def close_op_db(e=None):
    """Close the per-request operational SQLite connection if it was opened."""
    db = g.pop("op_db", None)
    if db is not None:
        db.close()


@contextmanager
def op_transaction(conn=None, immediate=False):
    """Explicit transaction context manager using BEGIN [IMMEDIATE], COMMIT, and ROLLBACK."""
    own_conn = conn is None
    db = conn or get_op_db_connection()
    try:
        db.execute("BEGIN IMMEDIATE;" if immediate else "BEGIN;")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        if own_conn:
            db.close()


def init_op_db(db_path=None):
    """Initialize the operational database from hospital_schema.sql with zero seed organizations."""
    path = db_path or Config.OPERATIONAL_DATABASE_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = get_op_db_connection(path)
    try:
        with open(Config.OPERATIONAL_SCHEMA_PATH, "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        conn.commit()
    finally:
        conn.close()


def ensure_op_db_initialized():
    """Initialize operational database on first run; never reset existing operational data."""
    if not os.path.exists(Config.OPERATIONAL_DATABASE_PATH):
        init_op_db(Config.OPERATIONAL_DATABASE_PATH)
