"""
AgentSpec — the ONLY thing you write to build a new agent.

The four graphs (scraper/ingester/informer/applier) are generic; an agent
is just: two Pydantic schemas + three prompts + rules + an applier prompt
+ tools. LLM structured-output replaces hand-written CSS extraction,
enrichment parsing and ranking code — that's why this version is shorter.

    spec = AgentSpec(
        name="job_finder",
        item_model=Job,            # what the scraper extracts from a page
        report_model=JobReport,    # what the ingester produces
        crawl_targets=[...],
        extract_prompt="...", enrich_prompt="...", rank_prompt="...",
        rules=[hot_job_rule], render=render_alert,
        applier_prompt="...", applier_tools=[...],
    )
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from pydantic import BaseModel


@dataclass
class AgentSpec:
    name: str

    # --- schemas (Pydantic = validation + LLM structured output for free)
    item_model: type[BaseModel]
    report_model: type[BaseModel]

    # --- scraper
    crawl_targets: list[str] | Callable[[], list[str]] = field(default_factory=list)
    extract_prompt: str = "Extract every item on this page."
    dedupe_field: str = "url"

    # --- ingester
    enrich_prompt: str = "Enrich this item with any extra info you can infer."
    enrich_tools: list = field(default_factory=list)      # e.g. web search, Apollo/SignalHire tools

    # --- informer
    rank_prompt: str = "Score 0-100 and categorize this report."
    rules: list[Callable[[dict], list[str]]] = field(default_factory=list)
    render: Callable[[dict, str], str] = lambda report, urgency: str(report)

    # --- applier (decoupled; a ReAct agent with tools)
    applier_prompt: str = "You act on the user's behalf. Use tools. If unsure, stop and say NEEDS_HUMAN."
    applier_tools: list = field(default_factory=list)

    def targets(self) -> list[str]:
        return self.crawl_targets() if callable(self.crawl_targets) else self.crawl_targets


class Ranking(BaseModel):
    """Fixed structured output the informer asks the LLM for."""
    score: float
    category: str
    one_line_reason: str
