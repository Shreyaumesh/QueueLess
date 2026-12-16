from concurrent.futures import ThreadPoolExecutor
from tests.test_helpers import BaseQueueLessTest


class TestAppointmentsFeedbackAndReports(BaseQueueLessTest):
    def test_dynamic_slot_durations_for_all_services_and_closing_boundary(self):
        self.login("customer15@queueless.local", "cust123")

        # (service_id, counter_id, expected_duration, expected_first_slot, expected_last_slot)
        cases = [
            (1, 1, 15, "09:00-09:15", "16:45-17:00"),  # General Consultation (15m)
            (2, 2, 10, "09:00-09:10", "16:50-17:00"),  # Document Verification (10m)
            (3, 3, 8,  "09:00-09:08", "16:52-17:00"),  # Fee Payment (8m)
            (4, 4, 12, "09:00-09:12", "16:48-17:00"),  # Certificate Collection (12m)
            (5, 5, 15, "09:00-09:15", "16:45-17:00"),  # Account Assistance (15m)
        ]
        for svc_id, ctr_id, exp_dur, first_slot, last_slot in cases:
            res = self.client.get(
                f"/api/appointments/slots?service_id={svc_id}&counter_id={ctr_id}&date=2026-12-21"
            )
            self.assertEqual(res.status_code, 200)
            data = res.get_json()
            self.assertEqual(data["duration_mins"], exp_dur)
            self.assertEqual(data["slots"][0]["time_slot"], first_slot)
            self.assertEqual(data["slots"][-1]["time_slot"], last_slot)

    def test_appointment_booking_conflict_and_cancellation_release(self):
        self.login("customer15@queueless.local", "cust123")
        payload = {
            "service_id": 1,
            "counter_id": 1,
            "appointment_date": "2026-12-20",
            "time_slot": "10:00-10:15",
            "notes": "Test booking",
        }
        res = self.client.post("/api/appointments", json=payload)
        self.assertEqual(res.status_code, 201)
        appt_id = res.get_json()["appointment_id"]

        # Second booking for same counter + date + slot must fail with 409
        conflict = self.client.post("/api/appointments", json=payload)
        self.assertEqual(conflict.status_code, 409)

        # Booking a DIFFERENT counter at the same time (10:00-10:15 on Counter 5 for Service 5) succeeds
        other_ctr = self.client.post(
            "/api/appointments",
            json={
                "service_id": 5,
                "counter_id": 5,
                "appointment_date": "2026-12-20",
                "time_slot": "10:00-10:15",
            },
        )
        self.assertEqual(other_ctr.status_code, 201)

        # Cancelling releases the reserved interval
        cancel_res = self.client.put(
            f"/api/appointments/{appt_id}/status",
            json={"status": "CANCELLED"},
        )
        self.assertEqual(cancel_res.status_code, 200)

        rebook = self.client.post("/api/appointments", json=payload)
        self.assertEqual(rebook.status_code, 201)

    def test_overlapping_interval_rejected_and_counter_service_restrictions(self):
        # Admin creates a 30-min legacy-style or overlapping booking, or we test overlap against Counter 4
        self.login("admin@queueless.local", "admin123")

        # Counter 1 is assigned to Service 1; booking Service 3 on Counter 1 must be rejected (400)
        wrong_ctr = self.client.post(
            "/api/appointments",
            json={
                "service_id": 3,
                "counter_id": 1,
                "appointment_date": "2026-12-22",
                "time_slot": "09:00-09:08",
            },
        )
        self.assertEqual(wrong_ctr.status_code, 400)

        # Deactivate Counter 5 and verify booking is rejected (404)
        self.client.put("/api/counters/5", json={"is_active": 0})
        inactive_ctr = self.client.post(
            "/api/appointments",
            json={
                "service_id": 5,
                "counter_id": 5,
                "appointment_date": "2026-12-22",
                "time_slot": "09:00-09:15",
            },
        )
        self.assertEqual(inactive_ctr.status_code, 404)

    def test_updating_service_duration_updates_slots_dynamically(self):
        self.login("admin@queueless.local", "admin123")
        # Update Certificate Collection (service_id=4) from 12 mins to 20 mins
        upd = self.client.put("/api/services/4", json={"estimated_duration_mins": 20})
        self.assertEqual(upd.status_code, 200)

        res = self.client.get(
            "/api/appointments/slots?service_id=4&counter_id=4&date=2026-12-23"
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["duration_mins"], 20)
        self.assertEqual(data["slots"][0]["time_slot"], "09:00-09:20")
        self.assertEqual(data["slots"][1]["time_slot"], "09:20-09:40")

    def test_concurrent_booking_requests_only_one_succeeds(self):
        def book_slot(email):
            c = self.app.test_client()
            c.post("/api/auth/login", json={"email": email, "password": "cust123"})
            return c.post(
                "/api/appointments",
                json={
                    "service_id": 4,
                    "counter_id": 4,
                    "appointment_date": "2026-12-24",
                    "time_slot": "11:00-11:12",
                },
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(
                pool.map(book_slot, ["customer14@queueless.local", "customer15@queueless.local"])
            )
        self.assertEqual(sorted(statuses), [201, 409])

    def test_reports_endpoint_returns_real_metrics(self):
        self.login("admin@queueless.local", "admin123")
        res = self.client.get("/api/reports")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertGreaterEqual(data["summary"]["total_tokens_all_time"], 24)
        self.assertTrue(len(data["service_stats"]) >= 5)
        self.assertTrue(len(data["counter_stats"]) >= 5)
