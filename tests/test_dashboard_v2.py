from tests.test_helpers import BaseQueueLessTest


class TestDashboardCommandCenter(BaseQueueLessTest):
    def test_dashboard_returns_staff_counter_and_hourly_intelligence(self):
        self.login("admin@queueless.local", "admin123")
        res = self.client.get("/api/dashboard")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()

        kpis = data["kpis"]
        self.assertIn("currently_serving", kpis)
        self.assertIn("busy_counters", kpis)
        self.assertIn("idle_counters", kpis)
        self.assertIn("longest_waiting", kpis)
        self.assertIn("most_requested_service", kpis)
        self.assertIn("peak_hour", kpis)

        # Staff performance leaderboard should be populated from real staff users
        staff = data["staff_performance"]
        self.assertGreaterEqual(len(staff), 4)
        self.assertEqual(staff[0]["rank"], 1)
        self.assertIn("availability", staff[0])

        # Counter intelligence should include utilization and imbalance check
        ci = data["counter_intelligence"]
        self.assertGreaterEqual(len(ci["counters"]), 5)
        self.assertIn("utilization_pct", ci["counters"][0])
        self.assertIsInstance(ci["recommendations"], list)

        # Hourly traffic should include avg_wait_minutes
        peak_hours = data["charts"]["peak_hours"]
        self.assertTrue(len(peak_hours) >= 1)
        self.assertIn("avg_wait_minutes", peak_hours[0])

    def test_dashboard_filters_by_service_and_empty_date(self):
        self.login("admin@queueless.local", "admin123")

        # Filter by service_id=1
        res_svc = self.client.get("/api/dashboard?service_id=1")
        self.assertEqual(res_svc.status_code, 200)
        for item in res_svc.get_json()["live_queue"]:
            self.assertEqual(item["service_id"], 1)

        # Filter by future date with no tokens -> graceful zero/empty state
        res_empty = self.client.get("/api/dashboard?date=2099-01-01")
        self.assertEqual(res_empty.status_code, 200)
        kpis = res_empty.get_json()["kpis"]
        self.assertEqual(kpis["total_tokens_today"], 0)
        self.assertEqual(kpis["avg_waiting_time"], 0)
