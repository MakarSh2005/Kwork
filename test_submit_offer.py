from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from playwright.sync_api import sync_playwright

from journal import Journal
from submit_offer import OfferForm, submit_offer


class SubmitOfferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(channel="chrome", headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "journal.sqlite3"
        self.journal = Journal(self.path)
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.draft = {"decision": "offer", "price": 500, "deadline_days": 2, "draft": "Test offer"}

    def set_form(self, confirmed=True):
        self.page.set_content("""
            <input id="price"><input id="deadline"><textarea id="message"></textarea>
            <button id="submit">Submit</button><span id="confirmation" hidden>Sent</span>
            <script>
              window.submissions = 0;
              document.querySelector('#submit').onclick = () => {
                window.submissions++;
                if (CONFIRMED) document.querySelector('#confirmation').hidden = false;
              };
            </script>
        """.replace("CONFIRMED", "true" if confirmed else "false"))
        return OfferForm(*(self.page.locator(f"#{name}") for name in (
            "price", "deadline", "message", "submit", "confirmation"
        )))

    def journal_status(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT status FROM offers WHERE project_id = 'project'").fetchone()[0]

    def test_confirmed_submission_and_retry(self):
        form = self.set_form()
        self.assertEqual(submit_offer(self.journal, "project", self.draft, form), "sent")
        self.assertEqual(form.message.input_value(), "Test offer")
        self.assertEqual(self.journal_status(), "sent")
        self.assertEqual(submit_offer(self.journal, "project", self.draft, form), "already_visible")
        self.assertEqual(self.page.evaluate("window.submissions"), 1)

    def test_unconfirmed_submission_remains_pending_and_blocks_retry(self):
        form = self.set_form(confirmed=False)
        self.assertEqual(submit_offer(self.journal, "project", self.draft, form), "unconfirmed")
        self.assertEqual(self.journal_status(), "pending")
        self.assertEqual(submit_offer(self.journal, "project", self.draft, form), "duplicate_or_limit")
        self.assertEqual(self.page.evaluate("window.submissions"), 1)
