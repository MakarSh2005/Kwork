from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from journal import Journal


class JournalTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "journal.sqlite3"
        self.journal = Journal(self.path)
        self.now = datetime(2026, 11, 17, 20, 59, tzinfo=timezone.utc)

    def reserve(self, project_id, now=None):
        return self.journal.reserve(
            project_id, 1000, "2 days", "Offer", now=self.now if now is None else now
        )

    def test_duplicate_survives_restart_and_midnight(self):
        self.assertTrue(self.reserve("project"))
        self.journal = Journal(self.path)
        self.assertFalse(self.reserve(" project ", self.now + timedelta(minutes=1)))

    def test_limit_includes_sent_and_resets_at_moscow_midnight(self):
        self.assertTrue(self.reserve("sent"))
        self.assertTrue(self.journal.mark_sent("sent"))
        self.assertFalse(self.journal.mark_sent("sent"))
        for i in range(19):
            self.assertTrue(self.reserve(str(i)))
        self.assertFalse(self.reserve("next"))
        self.assertTrue(self.reserve("next", self.now + timedelta(minutes=1)))

    def test_concurrent_reservations_respect_limit(self):
        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(self.reserve, map(str, range(40))))
        self.assertEqual(sum(results), 20)

    def test_concurrent_reservations_deduplicate(self):
        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(self.reserve, ["same"] * 24))
        self.assertEqual(sum(results), 1)
