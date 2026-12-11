"""Persistent, bounded queue for local background research."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from threading import Lock
from uuid import uuid4


TERMINAL = {"Complete", "Cancelled", "Failed", "Interrupted"}


class Cancelled(Exception):
    pass


class JobQueue:
    def __init__(self, run, database):
        self.run = run
        self.database = database
        self.lock = Lock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ultron-research")
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, chat_id TEXT NOT NULL, title TEXT NOT NULL,
                state TEXT NOT NULL, payload TEXT, error TEXT
            )""")
            db.execute("""UPDATE jobs SET state='Complete', payload=NULL WHERE state='Saving'
                          AND EXISTS (SELECT 1 FROM chats WHERE chats.id=jobs.chat_id)""")
            db.execute("""UPDATE jobs SET state='Interrupted'
                          WHERE state NOT IN ('Complete','Cancelled','Failed','Interrupted')""")

    @contextmanager
    def _db(self):
        with self.lock, closing(sqlite3.connect(self.database)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    @staticmethod
    def _public(row):
        if row is None:
            raise ValueError("Unknown research job.")
        return {
            "id": row["id"], "chat_id": row["chat_id"], "title": row["title"],
            "state": row["state"], "terminal": row["state"] in TERMINAL,
            "error": row["error"], "can_retry": row["state"] in {"Failed", "Interrupted"}
            and bool(row["payload"]),
        }

    def submit(self, body):
        key = uuid4().hex
        body = {**body, "id": str(uuid4())}
        with self._db() as db:
            active = db.execute("""SELECT count(*) FROM jobs
                WHERE state NOT IN ('Complete','Cancelled','Failed','Interrupted')""").fetchone()[0]
            if active >= 5:
                raise ValueError("The research queue is full.")
            db.execute("""DELETE FROM jobs WHERE id IN (
                SELECT id FROM jobs WHERE state IN ('Complete','Cancelled','Failed','Interrupted')
                ORDER BY rowid DESC LIMIT -1 OFFSET 29)""")
            db.execute("INSERT INTO jobs VALUES (?, ?, ?, 'Queued', ?, NULL)",
                       (key, body["id"], str(body.get("prompt") or "Document research")[:80],
                        json.dumps(body)))
            snapshot = self._public(db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone())
        self.pool.submit(self._run, key, body)
        return snapshot

    def _run(self, key, body):
        def progress(state):
            with self._db() as db:
                row = db.execute("SELECT state FROM jobs WHERE id=?", (key,)).fetchone()
                if row is None or row["state"] in TERMINAL:
                    raise Cancelled()
                db.execute("UPDATE jobs SET state=? WHERE id=?", (state, key))

        try:
            progress("Reading documents")
            self.run(body, progress)
        except Cancelled:
            return
        except Exception as error:
            with self._db() as db:
                db.execute("""UPDATE jobs SET state='Failed', error=? WHERE id=?
                    AND state NOT IN ('Complete','Cancelled','Failed','Interrupted')""",
                           (str(error), key))
        else:
            with self._db() as db:
                db.execute("""UPDATE jobs SET state='Complete', payload=NULL WHERE id=?
                    AND state NOT IN ('Complete','Cancelled','Failed','Interrupted')""", (key,))

    def cancel(self, key):
        with self._db() as db:
            db.execute("""UPDATE jobs SET state='Cancelled', payload=NULL WHERE id=?
                AND state NOT IN ('Saving','Complete','Cancelled','Failed','Interrupted')""", (key,))
            return self._public(db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone())

    def retry(self, key):
        with self._db() as db:
            row = db.execute("SELECT * FROM jobs WHERE id=?", (key,)).fetchone()
            if not self._public(row)["can_retry"]:
                raise ValueError("This job cannot be retried.")
            body = json.loads(row["payload"])
        return self.submit(body)

    def list(self):
        with self._db() as db:
            return [self._public(row) for row in db.execute("""SELECT id, chat_id, title, state,
                payload IS NOT NULL AS payload, error FROM jobs ORDER BY rowid DESC""")]
