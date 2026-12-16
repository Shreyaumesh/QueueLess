# QueueLess – Smart Token & Service Queue Management System

QueueLess is a full-stack, database-driven web application built for a **DBMS Laboratory Academic Project** using **Python (Flask)**, **SQLite (`sqlite3`)**, **HTML5/CSS3/Vanilla JS**, and **Chart.js** — with **no ORMs** so every SQL query, trigger, view, index, and transaction is explicit and inspectable.

## Quick Start

1. **Install dependencies** (Python 3.10+):
   ```bash
   pip install -r requirements.txt
   ```
2. **Run the application**:
   ```bash
   python3 app.py
   ```
   The database `database/queueless.db` is automatically initialized from `database/schema.sql` and seeded from `database/seed.sql` on first run.
3. **Open in browser**:
   `http://127.0.0.1:5050`

## Demo Credentials

| Role | Email | Password |
| :--- | :--- | :--- |
| **Admin** | `admin@queueless.local` | `admin123` |
| **Staff** | `staff1@queueless.local` | `staff123` |
| **Customer** | `customer1@queueless.local` | `cust123` |

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Documentation (`docs/`)
- [project_description.md](docs/project_description.md) – System architecture & Python-SQLite internals
- [database_design.md](docs/database_design.md) – Relational schema, 3NF normalization, triggers, views, indexes
- [er_diagram.md](docs/er_diagram.md) – Entity-Relationship diagram & cardinalities
- [sql_explanations.md](docs/sql_explanations.md) – SQL concepts demonstrated in `database/queries.sql`
- [feature_explanations.md](docs/feature_explanations.md) – 10-step module walkthroughs & DBMS Viva Q&A
- [testing_report.md](docs/testing_report.md) – Automated verification report
- [HOSPITAL_PLATFORM_DBMS.md](docs/HOSPITAL_PLATFORM_DBMS.md) – Operational Hospital & Clinic Platform DBMS architecture, ER diagram, transactions, and query plans

## Hospital & Clinic Platform Extension
- **Common Landing Page** (`/`): Side-by-side entry to **Demo Workspace** (`/demo`) and **QueueLess for Hospitals & Clinics**.
- **Hospital / Clinic Portal** (`/hospital/register`, `/hospital/login`, `/hospital/dashboard`): Multi-organization isolated workspaces starting with zero sample records. Supports consultation services, doctors, consultation rooms, walk-in patient registration with sequential tokens (`001`, `002`, ...), live queue management, waiting room display, and operational analytics.
- **Patient Portal** (`/patient/register`, `/patient/login`, `/patient/home`): Search registered clinics and hospitals by name/city/locality/service, view live queue counts, doctor availability, estimated waiting times, 4 Chart.js crowd/trend graphs, and track personal tokens via private tracking codes.
