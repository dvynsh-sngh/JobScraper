"""Shared runtime: one LLM factory + one Runtime bundle passed to graphs."""
from __future__ import annotations

import os
from dataclasses import dataclass

from langchain.chat_models import init_chat_model

from .datastore import Datastore, Schema
from .queue import Queue
from .spec import AgentSpec


def make_llm(temperature: float = 0):
    # provider-agnostic: MODEL="anthropic:claude-sonnet-4-5", "openai:gpt-4o", ...
    return init_chat_model(os.environ.get("MODEL", "anthropic:claude-sonnet-4-5"),
                           temperature=temperature)


@dataclass
class Runtime:
    spec: AgentSpec
    store: Datastore
    queue: Queue
    notifiers: dict          # channel -> callable(text, report)

    @classmethod
    def build(cls, spec: AgentSpec, notifiers: dict | None = None) -> "Runtime":
        os.makedirs("storage", exist_ok=True)
        store = Datastore(f"storage/{spec.name}.db")
        store.register(Schema("items", indexed=[spec.dedupe_field, "status"],
                              unique=[spec.dedupe_field]))
        store.register(Schema("reports", indexed=["status", "category", "score",
                                                  "source_item_id"], unique=["source_item_id"]))
        store.register(Schema("directives", indexed=["status", "intent", "report_id"]))
        queue = Queue(f"storage/{spec.name}_queue.db")
        default = {"default": lambda text, report: print(f"NOTIFY >>> {text}")}
        return cls(spec, store, queue, notifiers or default)
