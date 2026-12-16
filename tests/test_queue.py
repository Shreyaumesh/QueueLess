from tests.test_helpers import BaseQueueLessTest


class TestLiveQueueOperations(BaseQueueLessTest):
    def test_call_next_serve_complete_and_busy_counter(self):
        self.login("admin@queueless.local", "admin123")

        # Counter 1 already has token 19 (SERVING) in seed data -> call-next should fail 409
        busy_res = self.client.post("/api/queue/call-next", json={"counter_id": 1})
        self.assertEqual(busy_res.status_code, 409)

        # Counter 3 is idle -> call-next should pick waiting token FP-002 (token_id 21)
        call_res = self.client.post("/api/queue/call-next", json={"counter_id": 3})
        self.assertEqual(call_res.status_code, 200)
        called_id = call_res.get_json()["token_id"]
        self.assertEqual(call_res.get_json()["token_number"], "FP-002")

        # Transition CALLED -> SERVING -> COMPLETED
        serve_res = self.client.put(
            f"/api/tokens/{called_id}/status",
            json={"status": "SERVING", "counter_id": 3},
        )
        self.assertEqual(serve_res.status_code, 200)

        comp_res = self.client.put(
            f"/api/tokens/{called_id}/status",
            json={"status": "COMPLETED", "counter_id": 3},
        )
        self.assertEqual(comp_res.status_code, 200)

        # Verify completed token cannot re-enter WAITING
        reenter_res = self.client.put(
            f"/api/tokens/{called_id}/status",
            json={"status": "WAITING"},
        )
        self.assertEqual(reenter_res.status_code, 400)
