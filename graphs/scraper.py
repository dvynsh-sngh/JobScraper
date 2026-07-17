"""
Scraper graph:   plan ─► fetch ─► extract(LLM) ─► ingest ─┐
                   ▲______________________________________│  (next target)

LLM structured output replaces per-site CSS selectors: `spec.item_model`
(a Pydantic model) IS the extraction contract. Change what you scrape by
editing the model + prompt, not selector code.
"""
from __future__ import annotations

from typing import TypedDict

from langgraph.graph import StateGraph, START, END
from pydantic import create_model

from core.message import Message
from core.runtime import Runtime, make_llm
from tools.browser import fetch_html


class ScrapeState(TypedDict, total=False):
    targets: list[str]
    idx: int
    html: str
    items: list[dict]
    new_count: int


def build_scraper_graph(rt: Runtime):
    spec = rt.spec
    llm = make_llm()
    # ItemList = {"items": list[spec.item_model]} built dynamically
    ItemList = create_model("ItemList", items=(list[spec.item_model], ...))
    extractor = llm.with_structured_output(ItemList)

    def plan(state: ScrapeState):
        return {"targets": spec.targets(), "idx": 0, "new_count": 0}

    def fetch(state: ScrapeState):
        url = state["targets"][state["idx"]]
        return {"html": fetch_html(url)[:120_000]}

    def extract(state: ScrapeState):
        url = state["targets"][state["idx"]]
        result = extractor.invoke(
            f"{spec.extract_prompt}\n\nSource URL: {url}\n\nPAGE HTML:\n{state['html']}"
        )
        return {"items": [i.model_dump() for i in result.items]}

    def ingest(state: ScrapeState):
        new = state["new_count"]
        for item in state["items"]:
            key = item.get(spec.dedupe_field)
            if key and rt.store.exists("items", spec.dedupe_field, key):
                continue
            rid = rt.store.insert("items", {**item, "status": "new"})
            if rid:
                rt.queue.put(Message(topic="raw_items", payload={"item_id": rid},
                                     source="scraper"))
                new += 1
        return {"idx": state["idx"] + 1, "new_count": new}

    def more_targets(state: ScrapeState):
        return "fetch" if state["idx"] < len(state["targets"]) else END

    g = StateGraph(ScrapeState)
    g.add_node("plan", plan)
    g.add_node("fetch", fetch)
    g.add_node("extract", extract)
    g.add_node("ingest", ingest)
    g.add_edge(START, "plan")
    g.add_edge("plan", "fetch")
    g.add_edge("fetch", "extract")
    g.add_edge("extract", "ingest")
    g.add_conditional_edges("ingest", more_targets)
    return g.compile()
