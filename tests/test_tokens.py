from tests.test_helpers import BaseQueueLessTest


class TestTokenLifecycle(BaseQueueLessTest):
    def test_generate_token_and_prevent_duplicate_active(self):
        self.login("customer15@queueless.local", "cust123")
        res = self.client.post("/api/tokens", json={"service_id": 1, "notes": "First visit"})
        self.assertEqual(res.status_code, 201)
        token = res.get_json()["token"]
        self.assertTrue(token["token_number"].startswith("GC-"))
        self.assertGreaterEqual(token["queue_position"], 1)

        # Duplicate active token for same customer + service should return 409
        dup = self.client.post("/api/tokens", json={"service_id": 1})
        self.assertEqual(dup.status_code, 409)

        # Customer can cancel their own waiting token
        cancel_res = self.client.put(
            f"/api/tokens/{token['token_id']}/status",
            json={"status": "CANCELLED"},
        )
        self.assertEqual(cancel_res.status_code, 200)
