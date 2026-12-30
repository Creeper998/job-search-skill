import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "batch.py"
spec = importlib.util.spec_from_file_location("batch", SCRIPT)
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.pdf = self.root / "fake.pdf"
        self.pdf.write_bytes(b"%PDF-1.4\nsynthetic fixture")
        self.row = dict(job_id="employer:1", company="Example", role="Engineer", link="https://example.com/job/1",
                        channel="email", account="candidate@example.com", recipient="hr@example.com",
                        subject="Role", body="Draft", attachment="fake.pdf", score=9,
                        hard_requirements_met=True, kind="application")
        self.source = self.root / "batch.json"
        self.review = self.root / "review.json"
        self.source.write_text(json.dumps([self.row]))
        self.lock = batch.review(self.source, self.review)
        self.ledger = self.root / "ledger.sqlite"

    def test_message_and_attachment_changes_rejected(self):
        batch.verify(self.review, self.lock["digest"])
        altered = json.loads(self.review.read_text())
        altered["rows"][0]["recipient"] = "other@example.com"
        self.review.write_text(json.dumps(altered))
        with self.assertRaises(ValueError):
            batch.verify(self.review, self.lock["digest"])
        self.review.write_text(json.dumps(self.lock))
        self.pdf.write_bytes(b"%PDF-1.4\nchanged")
        with self.assertRaises(ValueError):
            batch.verify(self.review, self.lock["digest"])

    def test_duplicate_and_daily_cap(self):
        conn = batch.db(self.ledger)
        self.addCleanup(conn.close)
        row = self.lock["rows"][0]
        batch.reserve(conn, row, self.lock["digest"], 1, True)
        with self.assertRaises(ValueError):
            batch.reserve(conn, row, self.lock["digest"], 1, True)
        with self.assertRaises(ValueError):
            batch.reserve(conn, dict(row, job_id="employer:2"), self.lock["digest"], 1, True)
        batch.record(conn, row["job_id"], "application", "sent", "synthetic-receipt")
        batch.followup(conn, row["job_id"], "application", "interview", "synthetic-reply")
        batch.record(conn, row["job_id"], "application", "sent", "synthetic-receipt")
        with self.assertRaises(ValueError):
            batch.retry(conn, row["job_id"], "application", "not permitted")

    def test_concurrency_and_uncertain(self):
        batch.db(self.ledger).close()
        def worker(_):
            conn = batch.db(self.ledger)
            try:
                batch.reserve(conn, self.lock["rows"][0], self.lock["digest"], 5)
                return True
            except ValueError:
                return False
            finally:
                conn.close()
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(worker, range(4))), 1)
        conn = batch.db(self.ledger)
        self.addCleanup(conn.close)
        batch.record(conn, self.row["job_id"], "application", "uncertain", "no receipt")
        with self.assertRaises(ValueError):
            batch.reserve(conn, self.lock["rows"][0], self.lock["digest"], 5)
        batch.retry(conn, self.row["job_id"], "application", "confirmed not delivered, authorized")
        batch.reserve(conn, self.lock["rows"][0], self.lock["digest"], 5)

    def test_automatic_guard_and_internal_attachment(self):
        conn = batch.db(self.ledger)
        self.addCleanup(conn.close)
        with self.assertRaises(ValueError):
            batch.reserve(conn, dict(self.lock["rows"][0], score=7), self.lock["digest"], 5, True)
        self.pdf.rename(self.root / "fake.zh-ref.pdf")
        with self.assertRaises(ValueError):
            batch.validate_rows([dict(self.row, attachment="fake.zh-ref.pdf")], self.root)
        with self.assertRaises(ValueError):
            batch.private(batch.REPO / "secret.json")

if __name__ == "__main__":
    unittest.main()
