"""
Applier — the decoupled action module, now literally an agent:
`create_react_agent` with browser tools + whatever spec.applier_tools adds
(vault lookups, order-writing, WhatsApp send...).

The wrapper keeps the directive state machine:
    pending -> in_progress -> done | failed | needs_human
The agent is instructed to end with DONE / NEEDS_HUMAN — anything unsure
escalates to you instead of guessing.
"""
from __future__ import annotations

from langgraph.prebuilt import create_react_agent

from core.runtime import Runtime, make_llm
from tools.browser import BROWSER_TOOLS, close_browser


def build_applier(rt: Runtime):
    spec = rt.spec
    agent = create_react_agent(
        make_llm(),
        tools=BROWSER_TOOLS + spec.applier_tools,
        prompt=(
            spec.applier_prompt
            + "\n\nRules: never invent credentials or personal data — use tools to "
              "fetch them. If a captcha/OTP appears, data is missing, or the action "
              "is ambiguous or risky, stop and end with: NEEDS_HUMAN <reason>. "
              "When finished successfully end with: DONE <summary>."
        ),
    )

    def handle_directive(directive_id: str):
        d = rt.store.get("directives", directive_id)
        if d is None or d.get("status") not in ("pending", "retry"):
            return
        report = rt.store.get("reports", d["report_id"]) or {}
        rt.store.update("directives", directive_id, {"status": "in_progress"})
        try:
            out = agent.invoke(
                {"messages": [("user",
                    f"Intent: {d['intent']}\n\nREPORT:\n{report}\n\n"
                    f"Carry out this intent on the user's behalf.")]},
                config={"recursion_limit": 40},
            )
            final = out["messages"][-1].content
            status = "needs_human" if "NEEDS_HUMAN" in str(final) else "done"
            rt.store.update("directives", directive_id,
                            {"status": status, "result": str(final)[:2000]})
        except Exception as e:
            rt.store.update("directives", directive_id,
                            {"status": "failed", "error": str(e)})
            raise
        finally:
            close_browser.func()

    return handle_directive
