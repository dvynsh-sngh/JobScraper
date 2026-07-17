"""
Informer graph:  load ─► rank(LLM structured) ─► rules ─► dispatch ─► END

Rules are plain Python functions in the spec — trivially readable/editable:

    def hot_job(r):  # report dict -> action strings
        if (r.get("base_pay_lpa") or 0) >= 25 and r.get("posted_days_ago", 99) <= 3:
            return ["notify:urgent", "directive:apply"]
        return []

Actions: "notify:<channel>"  -> rt.notifiers[channel](text, report)
         "directive:<intent>"-> directive row + message for the (decoupled) applier
         "tag:<label>"
"""
from __future__ import annotations

from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from core.message import Message
from core.runtime import Runtime, make_llm
from core.spec import Ranking


class InformState(TypedDict, total=False):
    report_id: str
    report: dict
    actions: list[str]


def build_informer_graph(rt: Runtime):
    spec = rt.spec
    ranker = make_llm().with_structured_output(Ranking)

    def load(state: InformState):
        report = rt.store.get("reports", state["report_id"])
        if report is None:
            raise ValueError(f"report {state['report_id']} missing")
        return {"report": report}

    def rank(state: InformState):
        r = ranker.invoke(f"{spec.rank_prompt}\n\nREPORT:\n{state['report']}")
        report = {**state["report"], "score": r.score, "category": r.category,
                  "rank_reason": r.one_line_reason}
        return {"report": report}

    def rules(state: InformState):
        actions: list[str] = []
        for rule in spec.rules:
            actions.extend(rule(state["report"]))
        return {"actions": actions}

    def dispatch(state: InformState):
        report, rid = state["report"], state["report_id"]
        report["matched_actions"] = state["actions"]
        report["status"] = "informed" if state["actions"] else "ranked"
        rt.store.update("reports", rid, report)

        for action in state["actions"]:
            kind, _, arg = action.partition(":")
            if kind == "notify":
                fn = rt.notifiers.get(arg) or rt.notifiers.get("default")
                fn(spec.render(report, arg), report)
            elif kind == "directive":
                did = rt.store.insert("directives", {
                    "intent": arg, "report_id": rid, "status": "pending"})
                rt.queue.put(Message(topic="directives", payload={"directive_id": did},
                                     source="informer"))
            elif kind == "tag":
                rt.store.update("reports", rid,
                                {"tags": report.get("tags", []) + [arg]})
        return {}

    g = StateGraph(InformState)
    for name, fn in [("load", load), ("rank", rank), ("rules", rules), ("dispatch", dispatch)]:
        g.add_node(name, fn)
    g.add_edge(START, "load")
    g.add_edge("load", "rank")
    g.add_edge("rank", "rules")
    g.add_edge("rules", "dispatch")
    g.add_edge("dispatch", END)
    return g.compile()
