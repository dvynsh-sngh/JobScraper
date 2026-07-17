"""Own queue (not SQS). SQLite, topics, at-least-once, visibility timeout.
Lease is a single atomic UPDATE...RETURNING inside BEGIN IMMEDIATE, so
multiple *processes* can consume the same topic safely (scale-out ready).
Swap for Redis/Postgres later by reimplementing put/get/ack/nack."""
from __future__ import annotations

import sqlite3
import time
from typing import Optional

from .message import Message


class Queue:
    def __init__(self, db_path: str, visibility_timeout: int = 300, max_attempts: int = 5):
        self.db_path, self.visibility_timeout, self.max_attempts = db_path, visibility_timeout, max_attempts
        with self._conn() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY, topic TEXT NOT NULL, body TEXT NOT NULL,
                attempts INTEGER DEFAULT 0, visible_at REAL DEFAULT 0, created_at REAL)""")
            c.execute("CREATE INDEX IF NOT EXISTS idx_tv ON messages(topic, visible_at, created_at)")

    def _conn(self):
        conn = sqlite3.connect(self.db_path, timeout=30, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def put(self, msg: Message):
        with self._conn() as c:
            c.execute("INSERT OR IGNORE INTO messages VALUES (?,?,?,0,0,?)",
                      (msg.id, msg.topic, msg.to_json(), msg.created_at))

    def get(self, topic: str) -> Optional[Message]:
        now = time.time()
        with self._conn() as c:
            c.execute("BEGIN IMMEDIATE")  # cross-process exclusive lease
            try:
                row = c.execute(
                    """UPDATE messages SET attempts=attempts+1, visible_at=?
                       WHERE id = (SELECT id FROM messages
                                   WHERE topic=? AND visible_at<=? AND attempts<?
                                   ORDER BY created_at LIMIT 1)
                       RETURNING body, attempts""",
                    (now + self.visibility_timeout, topic, now, self.max_attempts),
                ).fetchone()
                # dead-letter anything over the attempt cap
                c.execute("UPDATE messages SET topic=topic||'.dlq' WHERE topic=? AND attempts>=? AND visible_at<=?",
                          (topic, self.max_attempts, now))
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise
        if not row:
            return None
        msg = Message.from_json(row[0])
        msg.attempts = row[1]
        return msg

    def ack(self, msg: Message):
        with self._conn() as c:
            c.execute("DELETE FROM messages WHERE id=?", (msg.id,))

    def nack(self, msg: Message, delay: int = 10):
        with self._conn() as c:
            c.execute("UPDATE messages SET visible_at=? WHERE id=?", (time.time() + delay, msg.id))

    def size(self, topic: str) -> int:
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM messages WHERE topic=?", (topic,)).fetchone()[0]
