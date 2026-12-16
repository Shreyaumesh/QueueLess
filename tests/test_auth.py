from tests.test_helpers import BaseQueueLessTest


class TestAuthAndRBAC(BaseQueueLessTest):
    def test_register_and_login_customer(self):
        res = self.client.post(
            "/api/auth/register",
            json={
                "full_name": "Test Student",
                "email": "student@example.com",
                "phone": "9999999999",
                "password": "secret123",
            },
        )
        self.assertEqual(res.status_code, 201)
        login_res = self.login("student@example.com", "secret123")
        self.assertEqual(login_res.status_code, 200)
        self.assertEqual(login_res.get_json()["user"]["role"], "CUSTOMER")

    def test_sql_injection_blocked_on_login(self):
        res = self.login("' OR '1'='1", "anything")
        self.assertEqual(res.status_code, 401)

    def test_rbac_blocks_customer_from_admin_and_staff_routes(self):
        # Unauthenticated -> 401
        self.assertEqual(self.client.get("/api/users").status_code, 401)

        # Customer -> 403 on admin/staff endpoints
        self.login("customer1@queueless.local", "cust123")
        self.assertEqual(self.client.get("/api/users").status_code, 403)
        self.assertEqual(self.client.get("/api/reports").status_code, 403)
        self.assertEqual(
            self.client.post("/api/queue/call-next", json={"counter_id": 1}).status_code,
            403,
        )

    def test_staff_blocked_from_admin_users_route(self):
        self.login("staff1@queueless.local", "staff123")
        self.assertEqual(self.client.get("/api/users").status_code, 403)
        self.assertEqual(self.client.get("/api/reports").status_code, 200)
