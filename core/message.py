"""
Message envelope — the single unit that travels through the queue.

Every stage communicates by passing Messages. The payload is stage-specific:
  scraper  -> {"kind": "raw_item",  "item_id": ...}
  ingester -> {"kind": "report",    "report_id": ...}
  informer -> {"kind": "directive", "directive_id": ...}   (for applier)
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class Message:
    topic: str                          # e.g. "raw_items", "reports", "directives"
    payload: dict[str, Any]
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created_at: float = field(default_factory=time.time)
    attempts: int = 0
    source: str = ""                    # module that produced it, for tracing

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, raw: str) -> "Message":
        return cls(**json.loads(raw))
