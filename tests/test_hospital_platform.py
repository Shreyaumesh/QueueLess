import os
import re
import tempfile
import unittest
from app import create_app
from config import Config
from database.db import init_db
from database.hospital_db import get_op_db_connection, init_op_db


def _extract_csrf(html_bytes):
    m = re.search(rb'<meta name="csrf-token" content="([^"]+)"', html_bytes)
    return m.group(1).decode("utf-8") if m else ""


class TestHospitalAndPatientPlatform(unittest.TestCase):
    def setUp(self):
        self.demo_fd, self.demo_path = tempfile.mkstemp(suffix=".db")
        self.op_fd, self.op_path = tempfile.mkstemp(suffix=".db")
        self._orig_demo = Config.DATABASE_PATH
        self._orig_op = Config.OPERATIONAL_DATABASE_PATH

        Config.DATABASE_PATH = self.demo_path
        Config.OPERATIONAL_DATABASE_PATH = self.op_path

        init_db(db_path=self.demo_path, with_seed=True)
        init_op_db(db_path=self.op_path)

        self.app = create_app({
            "TESTING": True,
            "DATABASE_PATH": self.demo_path,
            "OPERATIONAL_DATABASE_PATH": self.op_path,
        })
        self.hosp_client = self.app.test_client()
        self.pat_client = self.app.test_client()

    def tearDown(self):
        Config.DATABASE_PATH = self._orig_demo
        Config.OPERATIONAL_DATABASE_PATH = self._orig_op
        for fd, path in [(self.demo_fd, self.demo_path), (self.op_fd, self.op_path)]:
            os.close(fd)
            if os.path.exists(path):
                os.unlink(path)

    def _hosp_csrf(self):
        res = self.hosp_client.get("/hospital/register")
        return _extract_csrf(res.data)

    def _pat_csrf(self):
        res = self.pat_client.get("/patient/register")
        return _extract_csrf(res.data)

    def test_landing_page_and_empty_operational_db(self):
        res = self.hosp_client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Spend less time waiting.", res.data)
        self.assertIn(b"Explore QueueLess Demo", res.data)
        self.assertIn(b"QueueLess for Hospitals &amp; Clinics", res.data)

        conn = get_op_db_connection(self.op_path)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM hospitals").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM doctors").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM tokens").fetchone()[0], 0)
        finally:
            conn.close()

    def test_csrf_enforced_on_operational_mutations(self):
        res = self.hosp_client.post("/hospital/api/auth/register", json={"hospital_name": "NoCSRF"})
        self.assertEqual(res.status_code, 403)

    def test_end_to_end_hospital_patient_sync_and_isolation(self):
        # 1. Register XYZ Clinic
        h_csrf = self._hosp_csrf()
        reg = self.hosp_client.post(
            "/hospital/api/auth/register",
            headers={"X-CSRF-Token": h_csrf},
            json={
                "hospital_name": "XYZ Clinic",
                "org_type": "Clinic",
                "admin_name": "Admin XYZ",
                "email": "admin@xyzclinic.test",
                "phone": "9800000001",
                "city": "Bengaluru",
                "locality": "Indiranagar",
                "address": "100 Feet Road, Indiranagar",
                "password": "password123",
                "confirm_password": "password123",
            },
        )
        self.assertEqual(reg.status_code, 201)
        xyz_id = reg.get_json()["admin"]["hospital_id"]

        # 2. First-time dashboard is all zeros
        dash = self.hosp_client.get("/hospital/api/dashboard").get_json()
        self.assertEqual(dash["kpis"]["todays_patients"], 0)
        self.assertEqual(dash["kpis"]["waiting"], 0)
        self.assertEqual(dash["kpis"]["services_count"], 0)
        self.assertIsNone(dash["kpis"]["avg_wait_mins"])

        # 3. Create General Consultation (10 mins) & Dr. Ananya (Available) & Room 1
        svc_res = self.hosp_client.post(
            "/hospital/api/services",
            headers={"X-CSRF-Token": h_csrf},
            json={"service_name": "General Consultation", "expected_duration_mins": 10},
        )
        self.assertEqual(svc_res.status_code, 201)
        svc_id = svc_res.get_json()["service"]["service_id"]

        rm_res = self.hosp_client.post(
            "/hospital/api/rooms",
            headers={"X-CSRF-Token": h_csrf},
            json={"room_name": "Room 1", "service_id": svc_id},
        )
        self.assertEqual(rm_res.status_code, 201)
        rm_id = rm_res.get_json()["room"]["room_id"]

        doc_res = self.hosp_client.post(
            "/hospital/api/doctors",
            headers={"X-CSRF-Token": h_csrf},
            json={
                "doctor_name": "Dr. Ananya Rao",
                "specialization": "General Physician",
                "service_id": svc_id,
                "room_id": rm_id,
                "expected_duration_mins": 10,
                "availability_status": "Available",
            },
        )
        self.assertEqual(doc_res.status_code, 201)

        # Force open so test passes regardless of time of day
        self.hosp_client.put(
            "/hospital/api/settings",
            headers={"X-CSRF-Token": h_csrf},
            json={"is_open_override": "1"},
        )

        # 4. Register 5 walk-in patients -> tokens 001..005
        tokens = []
        for i in range(1, 6):
            p_res = self.hosp_client.post(
                "/hospital/api/patients/register",
                headers={"X-CSRF-Token": h_csrf},
                json={"full_name": f"Walkin Patient {i}", "service_id": svc_id},
            )
            self.assertEqual(p_res.status_code, 201)
            tok = p_res.get_json()["token"]
            self.assertEqual(tok["token_number"], f"{i:03d}")
            tokens.append(tok)

        # 5. Patient registers in separate browser session
        p_csrf = self._pat_csrf()
        pat_reg = self.pat_client.post(
            "/patient/api/auth/register",
            headers={"X-CSRF-Token": p_csrf},
            json={
                "full_name": "Public User",
                "email": "public@test.com",
                "password": "password123",
                "confirm_password": "password123",
                "city": "Bengaluru",
                "locality": "Indiranagar",
            },
        )
        self.assertEqual(pat_reg.status_code, 201)

        # Role isolation check: patient cannot access hospital admin API
        self.assertEqual(self.pat_client.get("/hospital/api/dashboard").status_code, 401)

        # 6. Patient searches for XYZ Clinic -> 5 waiting, 50 mins estimated wait
        search = self.pat_client.get("/patient/api/hospitals?q=XYZ").get_json()
        self.assertEqual(len(search["hospitals"]), 1)
        svc_info = search["hospitals"][0]["services"][0]
        self.assertEqual(svc_info["waiting_count"], 5)
        self.assertEqual(svc_info["predicted_wait_mins"], 50)

        # 7. Admin calls next (001) and starts consultation
        call_res = self.hosp_client.post(
            "/hospital/api/queue/call-next",
            headers={"X-CSRF-Token": h_csrf},
            json={"service_id": svc_id},
        )
        self.assertEqual(call_res.status_code, 200)
        start_res = self.hosp_client.post(
            f"/hospital/api/queue/{tokens[0]['token_id']}/status",
            headers={"X-CSRF-Token": h_csrf},
            json={"status": "In Consultation"},
        )
        self.assertEqual(start_res.status_code, 200)

        # 8. Patient live detail reflects 4 waiting and current_token 001 (and no private names!)
        detail_res = self.pat_client.get(f"/patient/api/hospitals/{xyz_id}?service_id={svc_id}")
        detail = detail_res.get_json()
        self.assertEqual(detail["estimate"]["waiting_count"], 4)
        self.assertEqual(detail["current_token"], "001")
        self.assertNotIn("Walkin Patient 1", detail_res.get_data(as_text=True))

        # 9. Complete consultation 001
        comp_res = self.hosp_client.post(
            f"/hospital/api/queue/{tokens[0]['token_id']}/status",
            headers={"X-CSRF-Token": h_csrf},
            json={"status": "Completed"},
        )
        self.assertEqual(comp_res.status_code, 200)

        dash_after = self.hosp_client.get("/hospital/api/dashboard").get_json()
        self.assertEqual(dash_after["kpis"]["completed"], 1)
        self.assertEqual(dash_after["kpis"]["waiting"], 4)

        # 10. Private token tracking by tracking_code works; guessing fails
        self.assertEqual(self.pat_client.get("/patient/api/track?code=002").status_code, 404)
        tr_res = self.pat_client.get(f"/patient/api/track?code={tokens[1]['tracking_code']}")
        self.assertEqual(tr_res.status_code, 200)
        self.assertEqual(tr_res.get_json()["token"]["token_number"], "002")

        # 11. Second hospital ABC Hospital starts with 0 records and is isolated
        abc_client = self.app.test_client()
        abc_csrf = _extract_csrf(abc_client.get("/hospital/register").data)
        abc_reg = abc_client.post(
            "/hospital/api/auth/register",
            headers={"X-CSRF-Token": abc_csrf},
            json={
                "hospital_name": "ABC Hospital",
                "org_type": "Hospital",
                "admin_name": "Admin ABC",
                "email": "admin@abchospital.test",
                "phone": "9800000002",
                "city": "Bengaluru",
                "locality": "Koramangala",
                "address": "Koramangala 4th Block",
                "password": "password123",
                "confirm_password": "password123",
            },
        )
        self.assertEqual(abc_reg.status_code, 201)
        abc_dash = abc_client.get("/hospital/api/dashboard").get_json()
        self.assertEqual(abc_dash["kpis"]["todays_patients"], 0)
        self.assertEqual(abc_dash["kpis"]["services_count"], 0)

        # ABC Hospital cannot modify XYZ Clinic's token
        forbid = abc_client.post(
            f"/hospital/api/queue/{tokens[1]['token_id']}/status",
            headers={"X-CSRF-Token": abc_csrf},
            json={"status": "Cancelled"},
        )
        self.assertEqual(forbid.status_code, 404)
