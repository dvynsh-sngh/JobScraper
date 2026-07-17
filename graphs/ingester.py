"""
Ingester graph:  load ─► enrich(LLM+tools) ─► store_report ─► END

Enrichment is a ReAct agent when spec.enrich_tools is non-empty (web
search, SignalHire/Apollo lookups...), otherwise a single structured LLM
call. Either way the output is forced into `spec.report_model`, so the
report schema is guaranteed.
"""
from __future__ import annotations

from typing import TypedDict

from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import create_react_agent

from core.message import Message
from core.runtime import Runtime, make_llm


class IngestState(TypedDict, total=False):
    item_id: str
    raw: dict
    report: dict


def build_ingester_graph(rt: Runtime):
    spec = rt.spec
    llm = make_llm()
    structured = llm.with_structured_output(spec.report_model)
    enrich_agent = (
        create_react_agent(llm, tools=spec.enrich_tools,
                           response_format=spec.report_model)
        if spec.enrich_tools else None
    )

    def load(state: IngestState):
        raw = rt.store.get("items", state["item_id"])
        if raw is None:
            raise ValueError(f"item {state['item_id']} missing")
        return {"raw": raw}

    def enrich(state: IngestState):
        prompt = f"{spec.enrich_prompt}\n\nRAW ITEM:\n{state['raw']}"
        if enrich_agent:
            out = enrich_agent.invoke({"messages": [("user", prompt)]})
            report = out["structured_response"].model_dump()
        else:
            report = structured.invoke(prompt).model_dump()
        return {"report": report}

    def store_report(state: IngestState):
        report = {**state["report"], "source_item_id": state["item_id"], "status": "new"}
        report_id = rt.store.insert("reports", report)
        if report_id:
            rt.store.update("items", state["item_id"], {"status": "processed"})
            rt.queue.put(Message(topic="reports", payload={"report_id": report_id},
                                 source="ingester"))
        return {}

    g = StateGraph(IngestState)
    g.add_node("load", load)
    g.add_node("enrich", enrich)
    g.add_node("store_report", store_report)
    g.add_edge(START, "load")
    g.add_edge("load", "enrich")
    g.add_edge("enrich", "store_report")
    g.add_edge("store_report", END)
    return g.compile()
