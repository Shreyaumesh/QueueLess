from database.benchmark import run_sql_benchmarks
from database.db import get_db_connection
from tests.test_helpers import BaseQueueLessTest


class TestQueueLessOptimizations(BaseQueueLessTest):
    def test_priority_queue_ordering_and_dynamic_wait_recalculation(self):
        # Customer 14 generates a normal token for service 2 (Document Verification)
        self.login("customer14@queueless.local", "cust123")
        r1 = self.client.post("/api/tokens", json={"service_id": 2, "priority_level": 0})
        self.assertEqual(r1.status_code, 201)
        normal_tok = r1.get_json()["token"]
        self.assertEqual(normal_tok["priority_level"], 0)
        self.assertIn("estimated_wait_mins", normal_tok)

        # Customer 15 requesting priority_level=2 is capped to 1 (Senior)
        self.login("customer15@queueless.local", "cust123")
        r_cap = self.client.post("/api/tokens", json={"service_id": 2, "priority_level": 2})
        self.assertEqual(r_cap.status_code, 201)
        self.assertEqual(r_cap.get_json()["token"]["priority_level"], 1)

        # Admin issues an urgent token (priority_level=2) for customer13 on service 2
        self.login("admin@queueless.local", "admin123")
        r2 = self.client.post("/api/tokens", json={"service_id": 2, "customer_id": 13, "priority_level": 2})
        self.assertEqual(r2.status_code, 201)
        urgent_tok = r2.get_json()["token"]
        self.assertEqual(urgent_tok["priority_level"], 2)

        # Staff clears any existing active token on Counter 2, then calls next token
        with get_db_connection(self.db_path) as db:
            db.execute(
                "UPDATE tokens SET status = 'COMPLETED', completed_at = CURRENT_TIMESTAMP "
                "WHERE counter_id = 2 AND status IN ('CALLED', 'SERVING')"
            )
            db.commit()
        self.login("staff2@queueless.local", "staff123")
        call_res = self.client.post("/api/queue/call-next", json={"counter_id": 2})
        self.assertEqual(call_res.status_code, 200)
        called = call_res.get_json()
        self.assertEqual(called["token_id"], urgent_tok["token_id"])

        # Normal token's estimated_wait_mins should still be >= 0 and persisted in DB
        with get_db_connection(self.db_path) as db:
            row = db.execute(
                "SELECT estimated_wait_mins FROM tokens WHERE token_id = ?",
                (normal_tok["token_id"],),
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertGreaterEqual(row["estimated_wait_mins"], 0)

    def test_public_display_board_and_live_tracker(self):
        # Public display board should work without login and expose no customer PII
        disp_res = self.client.get("/api/queue/display")
        self.assertEqual(disp_res.status_code, 200)
        disp_data = disp_res.get_json()
        self.assertIn("counters", disp_data)
        self.assertIn("waiting", disp_data)
        for item in disp_data["waiting"]:
            self.assertNotIn("customer_name", item)
            self.assertNotIn("email", item)
            self.assertNotIn("phone", item)

        # Create a token and track it via /api/queue/track
        self.login("customer15@queueless.local", "cust123")
        tok_res = self.client.post("/api/tokens", json={"service_id": 1, "priority_level": 1})
        self.assertEqual(tok_res.status_code, 201)
        token_number = tok_res.get_json()["token"]["token_number"]

        track_res = self.client.get(f"/api/queue/track?token={token_number}")
        self.assertEqual(track_res.status_code, 200)
        track_data = track_res.get_json()
        self.assertEqual(track_data["token"]["token_number"], token_number)
        self.assertIn("estimate", track_data)
        self.assertIn("predicted_wait_mins", track_data["estimate"])

    def test_simulation_dblab_and_sql_benchmarks(self):
        self.login("admin@queueless.local", "admin123")

        sim_res = self.client.post(
            "/api/simulation/run",
            json={
                "num_patients": 40,
                "num_doctors": 3,
                "avg_consult_mins": 10,
                "arrival_interval_mins": 4,
                "seed": 42,
            },
        )
        self.assertEqual(sim_res.status_code, 201)
        sim_data = sim_res.get_json()
        self.assertIn("baseline", sim_data)
        self.assertIn("optimized", sim_data)
        self.assertIn("improvements", sim_data)
        self.assertEqual(sim_data["arrivals_simulated"], 40)

        demo_res = self.client.post("/api/dblab/run-demo", json={"query_key": "waiting_by_service"})
        self.assertEqual(demo_res.status_code, 200)
        demo_data = demo_res.get_json()
        self.assertIn("sql", demo_data)
        self.assertIn("rows", demo_data)

        # Benchmark helper on 1,000 rows
        bench = run_sql_benchmarks(sizes=(1000,))
        self.assertIsInstance(bench, list)
        self.assertEqual(len(bench), 1)
        self.assertEqual(bench[0]["record_count"], 1000)
        self.assertGreater(bench[0]["speedup_factor"], 0)

    def test_service_usage_view_avoids_feedback_duplication(self):
        with get_db_connection(self.db_path) as db:
            view_rows = db.execute(
                "SELECT service_id, waiting_count, completed_count FROM service_usage_view"
            ).fetchall()
            for row in view_rows:
                actual_waiting = db.execute(
                    "SELECT COUNT(*) AS c FROM tokens WHERE service_id = ? AND status = 'WAITING'",
                    (row["service_id"],),
                ).fetchone()["c"]
                actual_completed = db.execute(
                    "SELECT COUNT(*) AS c FROM tokens WHERE service_id = ? AND status = 'COMPLETED'",
                    (row["service_id"],),
                ).fetchone()["c"]
                self.assertEqual(row["waiting_count"], actual_waiting)
                self.assertEqual(row["completed_count"], actual_completed)
