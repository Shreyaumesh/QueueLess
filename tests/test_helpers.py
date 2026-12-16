import os
import tempfile
import unittest
from app import create_app
from config import Config
from database.db import init_db


class BaseQueueLessTest(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")
        self._orig_db_path = Config.DATABASE_PATH
        Config.DATABASE_PATH = self.db_path
        init_db(db_path=self.db_path, with_seed=True)
        self.app = create_app({"TESTING": True, "DATABASE_PATH": self.db_path})
        self.client = self.app.test_client()

    def tearDown(self):
        Config.DATABASE_PATH = self._orig_db_path
        os.close(self.db_fd)
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def login(self, email, password):
        return self.client.post(
            "/api/auth/login",
            json={"email": email, "password": password},
        )
