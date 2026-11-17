from contextlib import closing
from datetime import datetime, timedelta, timezone
import sqlite3

MOSCOW = timezone(timedelta(hours=3))
DAILY_LIMIT = 20


class Journal:
    def __init__(self, path):
        self.path = path
        with closing(self._connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS offers (
                    project_id TEXT PRIMARY KEY NOT NULL,
                    price INTEGER NOT NULL CHECK (price > 0),
                    deadline TEXT NOT NULL,
                    text TEXT NOT NULL,
                    moscow_day TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('pending', 'sent'))
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS offers_day ON offers(moscow_day)")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=15)

    def reserve(self, project_id, price, deadline, text, *, now=None):
        """Record a pending offer. Return False for a duplicate or a full day."""
        project_id = project_id.strip()
        if not project_id or not deadline.strip() or not text.strip():
            raise ValueError("Project ID, deadline and offer text are required")
        if type(price) is not int or price <= 0:
            raise ValueError("Price must be a positive integer")
        if now is not None and now.utcoffset() is None:
            raise ValueError("now must include a timezone")

        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            day = (now if now is not None else datetime.now(MOSCOW)).astimezone(MOSCOW)
            day = day.date().isoformat()
            count = db.execute(
                "SELECT COUNT(*) FROM offers WHERE moscow_day = ?", (day,)
            ).fetchone()[0]
            if count >= DAILY_LIMIT:
                return False
            result = db.execute(
                """
                INSERT INTO offers (project_id, price, deadline, text, moscow_day, status)
                VALUES (?, ?, ?, ?, ?, 'pending')
                ON CONFLICT(project_id) DO NOTHING
                """,
                (project_id, price, deadline, text, day),
            )
            return result.rowcount == 1

    def contains(self, project_id):
        """Check whether an offer for this project has been reserved."""
        with closing(self._connect()) as db:
            return db.execute(
                "SELECT 1 FROM offers WHERE project_id = ?", (project_id.strip(),)
            ).fetchone() is not None

    def mark_sent(self, project_id):
        """Mark a pending offer sent after delivery is confirmed."""
        with closing(self._connect()) as db, db:
            result = db.execute(
                "UPDATE offers SET status = 'sent' WHERE project_id = ? AND status = 'pending'",
                (project_id.strip(),),
            )
            return result.rowcount == 1
