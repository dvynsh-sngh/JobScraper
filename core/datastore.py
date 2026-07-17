"""
Datastore — schema-per-agent, one API.

Each agent registers its own schemas (job_finder has jobs/reports,
ecommerce has products/orders) but every module talks to the store
through the same 5 methods: insert / get / update / query / exists.

SQLite implementation ships by default. To move to Postgres/Mongo later,
implement the same Datastore interface and swap it in the wiring — no
module code changes.

Convention: every record automatically gets `id`, `created_at`,
`updated_at`. Arbitrary fields are stored in a JSON `data` column, and
fields you declare in the schema's `indexed` list get real columns so
you can query them fast.
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class Schema:
    """Declares a collection. `indexed` fields become queryable columns."""
    name: str                                   # e.g. "jobs", "products", "reports"
    indexed: list[str] = field(default_factory=list)   # e.g. ["url", "status", "score"]
    unique: list[str] = field(default_factory=list)    # dedupe keys, e.g. ["url"]


class Datastore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.schemas: dict[str, Schema] = {}

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.row_factory = sqlite3.Row
        return conn

    # -- schema ---------------------------------------------------------
    def register(self, schema: Schema):
        self.schemas[schema.name] = schema
        cols = ", ".join(f"{f} TEXT" for f in schema.indexed)
        cols = (", " + cols) if cols else ""
        with self._conn() as c:
            c.execute(f"""
                CREATE TABLE IF NOT EXISTS {schema.name} (
                    id TEXT PRIMARY KEY,
                    data TEXT NOT NULL,
                    created_at REAL,
                    updated_at REAL{cols}
                )""")
            for f in schema.indexed:
                c.execute(f"CREATE INDEX IF NOT EXISTS idx_{schema.name}_{f} ON {schema.name}({f})")
            for f in schema.unique:
                c.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS uq_{schema.name}_{f} ON {schema.name}({f})")

    # -- CRUD -----------------------------------------------------------
    def insert(self, collection: str, record: dict[str, Any]) -> Optional[str]:
        """Insert a record. Returns its id, or None if a unique key collided (dedupe)."""
        schema = self.schemas[collection]
        rid = record.get("id") or uuid.uuid4().hex
        now = time.time()
        idx_cols = [f for f in schema.indexed]
        idx_vals = [str(record.get(f, "")) for f in idx_cols]
        placeholders = ", ".join("?" for _ in range(4 + len(idx_cols)))
        cols = "id, data, created_at, updated_at" + ("".join(f", {f}" for f in idx_cols))
        try:
            with self._conn() as c:
                c.execute(
                    f"INSERT INTO {collection} ({cols}) VALUES ({placeholders})",
                    [rid, json.dumps(record), now, now, *idx_vals],
                )
            return rid
        except sqlite3.IntegrityError:
            return None  # duplicate — already scraped/seen

    def get(self, collection: str, rid: str) -> Optional[dict]:
        with self._conn() as c:
            row = c.execute(f"SELECT * FROM {collection} WHERE id=?", (rid,)).fetchone()
        return self._hydrate(row)

    def update(self, collection: str, rid: str, patch: dict[str, Any]) -> bool:
        rec = self.get(collection, rid)
        if not rec:
            return False
        rec.update(patch)
        schema = self.schemas[collection]
        sets = ["data=?", "updated_at=?"] + [f"{f}=?" for f in schema.indexed]
        vals = [json.dumps(rec), time.time()] + [str(rec.get(f, "")) for f in schema.indexed]
        with self._conn() as c:
            c.execute(f"UPDATE {collection} SET {', '.join(sets)} WHERE id=?", [*vals, rid])
        return True

    def query(self, collection: str, where: dict[str, Any] | None = None,
              limit: int = 100, order_by: str = "created_at DESC") -> list[dict]:
        """Query on indexed fields only: query('jobs', {'status': 'new'})."""
        clause, vals = "", []
        if where:
            clause = "WHERE " + " AND ".join(f"{k}=?" for k in where)
            vals = [str(v) for v in where.values()]
        with self._conn() as c:
            rows = c.execute(
                f"SELECT * FROM {collection} {clause} ORDER BY {order_by} LIMIT ?",
                [*vals, limit],
            ).fetchall()
        return [self._hydrate(r) for r in rows]

    def exists(self, collection: str, field_name: str, value: str) -> bool:
        with self._conn() as c:
            row = c.execute(
                f"SELECT 1 FROM {collection} WHERE {field_name}=? LIMIT 1", (str(value),)
            ).fetchone()
        return row is not None

    @staticmethod
    def _hydrate(row) -> Optional[dict]:
        if row is None:
            return None
        rec = json.loads(row["data"])
        rec["id"] = row["id"]
        rec["_created_at"] = row["created_at"]
        rec["_updated_at"] = row["updated_at"]
        return rec
