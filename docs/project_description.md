# QueueLess – System Architecture & How Python Connects to SQLite

## 1. Three-Tier Architecture

1. **Presentation Layer (Frontend)**: HTML5, CSS3, Vanilla JavaScript, and Chart.js.
   - Sends HTTP `fetch()` requests (JSON) to Flask endpoints and updates the DOM dynamically.
   - Polls `/api/queue` every 5 seconds on the Live Queue page so queue updates appear without manual page reloads.
2. **Application Layer (Flask Backend)**: Python modules under `routes/`.
   - Validates input, checks `session` authentication and Role-Based Access Control (`ADMIN`, `STAFF`, `CUSTOMER`), and executes parameterized SQL queries (`?` placeholders) via `sqlite3`.
3. **Data Layer (SQLite)**: Single-file relational database at `database/queueless.db`.
   - Stores all tables, indexes, views, and triggers inside one portable binary file using B-Tree pages.

## 2. How Python's `sqlite3` Module Works (For DBMS Viva)

- **Database File (`.db`)**: SQLite stores tables and indexes in a single file (`database/queueless.db`) rather than running a separate database server process.
- **Database Connection (`sqlite3.connect`)**: Opens a session to the `.db` file. In `database/db.py`, `get_db_connection()` sets `row_factory = sqlite3.Row` (allowing dictionary-style column access like `row["token_number"]`) and executes `PRAGMA foreign_keys = ON;` on every connection (because SQLite disables FK enforcement by default for backward compatibility).
- **Cursor (`conn.execute(...)` / `conn.cursor()`)**: A cursor is a control structure that traverses records in a result set and executes SQL statements.
- **`cursor.execute(sql, params)`**: Compiles and runs a parameterized SQL statement safely. Using `?` placeholders binds user input as data, never executable SQL, preventing SQL Injection.
- **`cursor.fetchall()` / `cursor.fetchone()`**: Retrieves all remaining rows (or the next single row) from a `SELECT` query result.
- **`conn.commit()`**: Permanently writes all changes made in the current transaction to `queueless.db`.
- **`conn.rollback()`**: Reverts all uncommitted changes if an error occurs mid-transaction, preserving ACID atomicity.
