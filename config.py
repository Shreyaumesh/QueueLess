import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("QUEUELESS_SECRET_KEY", "queueless-dev-secret-key-2026")
    DATABASE_PATH = os.environ.get(
        "QUEUELESS_DB_PATH", os.path.join(BASE_DIR, "database", "queueless.db")
    )
    SCHEMA_PATH = os.path.join(BASE_DIR, "database", "schema.sql")
    SEED_PATH = os.path.join(BASE_DIR, "database", "seed.sql")
    OPERATIONAL_DATABASE_PATH = os.environ.get(
        "QUEUELESS_OP_DB_PATH", os.path.join(BASE_DIR, "database", "queueless_operational.db")
    )
    OPERATIONAL_SCHEMA_PATH = os.path.join(BASE_DIR, "database", "hospital_schema.sql")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
