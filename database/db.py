import os
import sqlite3
from contextlib import contextmanager
from flask import g
from config import Config


def get_db_connection(db_path=None):
    """Create a new SQLite connection with foreign keys, WAL mode, and busy timeout."""
    path = db_path or Config.DATABASE_PATH
    conn = sqlite3.connect(path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 15000;")
    return conn


def get_db():
    """Return the per-request SQLite connection stored on Flask's g object."""
    if "db" not in g:
        g.db = get_db_connection()
    return g.db


def close_db(e=None):
    """Close the per-request SQLite connection if it was opened."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def transaction(conn=None, immediate=False):
    """Explicit transaction context manager using BEGIN [IMMEDIATE], COMMIT, and ROLLBACK."""
    own_conn = conn is None
    db = conn or get_db_connection()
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


def init_db(db_path=None, with_seed=True):
    """Initialize the SQLite database from schema.sql and optionally seed.sql."""
    path = db_path or Config.DATABASE_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = get_db_connection(path)
    try:
        with open(Config.SCHEMA_PATH, "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        if with_seed and os.path.exists(Config.SEED_PATH):
            with open(Config.SEED_PATH, "r", encoding="utf-8") as f:
                conn.executescript(f.read())
        conn.commit()
    finally:
        conn.close()


def migrate_existing_db(db_path=None):
    """Safely apply additive migrations to an existing QueueLess DB without data loss."""
    path = db_path or Config.DATABASE_PATH
    if not os.path.exists(path):
        return
    conn = get_db_connection(path)
    try:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(tokens)").fetchall()}
        if "priority_level" not in cols:
            conn.execute("ALTER TABLE tokens ADD COLUMN priority_level INTEGER NOT NULL DEFAULT 0 CHECK (priority_level IN (0, 1, 2));")
        if "estimated_wait_mins" not in cols:
            conn.execute("ALTER TABLE tokens ADD COLUMN estimated_wait_mins REAL DEFAULT 0;")

        conn.executescript(
            """
            DROP VIEW IF EXISTS active_queue_view;
            CREATE VIEW active_queue_view AS
            SELECT
                t.token_id,
                t.token_number,
                t.token_date,
                t.daily_seq,
                t.status,
                t.priority_level,
                t.estimated_wait_mins,
                t.customer_id,
                u.full_name AS customer_name,
                u.phone AS customer_phone,
                t.service_id,
                s.service_name,
                s.service_code,
                s.estimated_duration_mins,
                t.counter_id,
                c.counter_name,
                t.served_by_staff_id,
                st.full_name AS staff_name,
                t.created_at,
                t.called_at,
                t.serving_started_at,
                ROUND((julianday('now', 'localtime') - julianday(t.created_at)) * 1440.0, 1) AS waiting_minutes
            FROM tokens t
            INNER JOIN users u ON t.customer_id = u.user_id
            INNER JOIN services s ON t.service_id = s.service_id
            LEFT JOIN counters c ON t.counter_id = c.counter_id
            LEFT JOIN users st ON t.served_by_staff_id = st.user_id
            WHERE t.status IN ('WAITING', 'CALLED', 'SERVING')
            ORDER BY t.priority_level DESC, t.created_at ASC, t.token_id ASC;

            DROP VIEW IF EXISTS service_usage_view;
            CREATE VIEW service_usage_view AS
            SELECT
                s.service_id,
                s.service_name,
                s.service_code,
                s.estimated_duration_mins,
                s.is_active,
                COUNT(DISTINCT t.token_id) AS total_tokens,
                COUNT(DISTINCT CASE WHEN t.status = 'WAITING' THEN t.token_id END) AS waiting_count,
                COUNT(DISTINCT CASE WHEN t.status = 'COMPLETED' THEN t.token_id END) AS completed_count,
                ROUND(AVG(
                    CASE
                        WHEN t.serving_started_at IS NOT NULL
                        THEN (julianday(t.serving_started_at) - julianday(t.created_at)) * 1440.0
                        ELSE NULL
                    END
                ), 1) AS avg_wait_minutes,
                ROUND(AVG(f.rating), 2) AS avg_rating,
                COUNT(DISTINCT f.feedback_id) AS feedback_count
            FROM services s
            LEFT JOIN tokens t ON s.service_id = t.service_id
            LEFT JOIN feedback f ON s.service_id = f.service_id
            GROUP BY s.service_id, s.service_name, s.service_code, s.estimated_duration_mins, s.is_active;

            CREATE TABLE IF NOT EXISTS simulation_runs (
                run_id              INTEGER PRIMARY KEY AUTOINCREMENT,
                run_by_user_id      INTEGER REFERENCES users(user_id) ON DELETE SET NULL,
                num_patients        INTEGER NOT NULL,
                num_counters        INTEGER NOT NULL,
                avg_service_mins    REAL    NOT NULL,
                arrival_rate_per_hr REAL    NOT NULL,
                priority_pct        REAL    NOT NULL DEFAULT 20,
                sim_duration_mins   INTEGER NOT NULL,
                random_seed         INTEGER NOT NULL,
                created_at          TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS simulation_results (
                result_id               INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id                  INTEGER NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
                strategy                TEXT    NOT NULL CHECK (strategy IN ('BASELINE_FIFO', 'OPTIMIZED_LEAST_WORKLOAD')),
                avg_wait_mins           REAL    NOT NULL,
                median_wait_mins        REAL    NOT NULL,
                p95_wait_mins           REAL    NOT NULL,
                max_wait_mins           REAL    NOT NULL,
                avg_queue_length        REAL    NOT NULL,
                tokens_completed        INTEGER NOT NULL,
                tokens_remaining        INTEGER NOT NULL,
                counter_utilization_pct REAL    NOT NULL,
                details_json            TEXT
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def ensure_db_initialized():
    """Initialize database on first run or safely migrate existing database."""
    if not os.path.exists(Config.DATABASE_PATH):
        init_db(with_seed=True)
    else:
        migrate_existing_db(Config.DATABASE_PATH)
