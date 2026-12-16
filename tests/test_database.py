import sqlite3
from database.db import get_db_connection, transaction
from tests.test_helpers import BaseQueueLessTest


class TestDatabaseConstraintsAndTriggers(BaseQueueLessTest):
    def test_foreign_key_constraint_enforced(self):
        conn = get_db_connection(self.db_path)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO tokens (token_number, token_date, daily_seq, customer_id, service_id, status)
                    VALUES ('XX-999', date('now', 'localtime'), 999, 99999, 1, 'WAITING')
                    """
                )
        finally:
            conn.close()

    def test_trigger_logs_queue_history_and_blocks_reentry(self):
        conn = get_db_connection(self.db_path)
        try:
            with transaction(conn):
                cur = conn.execute(
                    """
                    INSERT INTO tokens (token_number, token_date, daily_seq, customer_id, service_id, status)
                    VALUES ('GC-901', date('now', 'localtime'), 901, 20, 1, 'WAITING')
                    """
                )
                tid = cur.lastrowid

            hist = conn.execute(
                "SELECT new_status FROM queue_history WHERE token_id = ?", (tid,)
            ).fetchall()
            self.assertEqual([r["new_status"] for r in hist], ["WAITING"])

            with transaction(conn):
                conn.execute(
                    "UPDATE tokens SET status = 'COMPLETED' WHERE token_id = ?", (tid,)
                )

            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute(
                    "UPDATE tokens SET status = 'WAITING' WHERE token_id = ?", (tid,)
                )
        finally:
            conn.close()

    def test_trigger_blocks_feedback_on_non_completed_token(self):
        conn = get_db_connection(self.db_path)
        try:
            # Token 21 is WAITING
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute(
                    """
                    INSERT INTO feedback (token_id, customer_id, service_id, rating, comments)
                    VALUES (21, 19, 3, 5, 'Should fail')
                    """
                )
        finally:
            conn.close()

    def test_transaction_rollback_on_error(self):
        conn = get_db_connection(self.db_path)
        before_cnt = conn.execute("SELECT COUNT(*) FROM tokens").fetchone()[0]
        try:
            with transaction(conn):
                conn.execute(
                    """
                    INSERT INTO tokens (token_number, token_date, daily_seq, customer_id, service_id, status)
                    VALUES ('GC-902', date('now', 'localtime'), 902, 20, 1, 'WAITING')
                    """
                )
                raise RuntimeError("Simulated mid-transaction failure")
        except RuntimeError:
            pass
        after_cnt = conn.execute("SELECT COUNT(*) FROM tokens").fetchone()[0]
        conn.close()
        self.assertEqual(before_cnt, after_cnt)
