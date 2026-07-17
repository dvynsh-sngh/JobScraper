"""Job Finder & Applier — the entire agent in one file: schemas, prompts,
rules, applier tools. No subclassing; edit models/prompts to change behavior."""
from __future__ import annotations

import json
import os
from typing import Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from core.spec import AgentSpec


# ---- schemas (double as LLM extraction contracts) --------------------------
class Job(BaseModel):
    url: str = Field(description="absolute link to the job posting")
    title: str
    company: str = ""
    location: str = ""
    posted_text: str = Field("", description="raw posted-date text, e.g. '2 days ago'")


class JobReport(BaseModel):
    url: str
    title: str
    company: str = ""
    posted_days_ago: int = Field(99, description="days since posted; 99 if unknown")
    base_pay_lpa: Optional[float] = Field(None, description="estimated base pay in LPA")
    tech_stack: list[str] = []
    hr_contact: Optional[str] = None
    referral_possible: bool = False


# ---- enrichment tools (plug SignalHire/Apollo/web search here) --------------
@tool
def lookup_hr_contact(company: str) -> str:
    """Find an HR/recruiter contact for a company (stub: wire to SignalHire or
    Apollo.io API; return name + email/linkedin)."""
    return "not found (tool not wired to a provider yet)"


# ---- preset rules (plain functions: report dict -> action strings) ----------
def hot_job(r: dict) -> list[str]:
    """High paying + opened recently -> hurry: alert urgently and auto-apply."""
    if (r.get("base_pay_lpa") or 0) >= 25 and r.get("posted_days_ago", 99) <= 3:
        return ["notify:urgent", "directive:apply", "tag:hot"]
    return []


def good_backend_fit(r: dict) -> list[str]:
    if r.get("category") == "backend" and (r.get("score") or 0) >= 60:
        return ["notify:default"]
    return []


def referral_available(r: dict) -> list[str]:
    return ["notify:default", "tag:referral"] if r.get("referral_possible") else []


def render_alert(r: dict, urgency: str) -> str:
    head = "🔥 HURRY — high paying, opened recently, may close soon!\n" if urgency == "urgent" else ""
    return (f"{head}{r.get('title')} @ {r.get('company')}\n"
            f"Pay: {r.get('base_pay_lpa')} LPA | Posted {r.get('posted_days_ago')}d ago | "
            f"Referral: {'yes' if r.get('referral_possible') else 'no'}\n{r.get('url')}")


# ---- applier tools (vault access; agent uses these instead of raw secrets) --
@tool
def get_profile() -> str:
    """The user's profile: name, email, phone, resume file path."""
    p = json.loads(open("config/vault.json").read())["profile"] \
        if os.path.exists("config/vault.json") else {}
    return json.dumps(p)


@tool
def get_saved_session(site: str) -> str:
    """Path to a saved logged-in browser session for a site ('' if none).
    Pass it to open_browser as storage_state_path to skip login."""
    sessions = (json.loads(open("config/vault.json").read()).get("sessions", {})
                if os.path.exists("config/vault.json") else {})
    path = sessions.get(site, "")
    return path if path and os.path.exists(path) else ""


SPEC = AgentSpec(
    name="job_finder",
    item_model=Job,
    report_model=JobReport,
    crawl_targets=[
        # "https://www.linkedin.com/jobs/search/?keywords=python%20backend",
    ],
    extract_prompt="Extract every job posting on this page. Skip ads and navigation.",
    enrich_prompt=(
        "Build a job report from this raw posting. Parse posted_days_ago from the "
        "posted text. Infer tech_stack from the title/description. Estimate "
        "base_pay_lpa only if stated or confidently inferable, else null. "
        "Use lookup_hr_contact for the HR contact."
    ),
    enrich_tools=[lookup_hr_contact],
    rank_prompt=(
        "Score this job 0-100 for a backend engineer in India optimizing for "
        "high base pay and recency. Category: backend/frontend/data/other."
    ),
    rules=[hot_job, good_backend_fit, referral_available],
    render=render_alert,
    applier_prompt=(
        "You are a job-application agent acting for the user. Workflow: "
        "get_profile and get_saved_session first; open_browser to the job URL "
        "(with saved session if available); read_page; complete the application "
        "using profile data and upload_file for the resume; save_session after "
        "any login. Never submit if required fields are unknown."
    ),
    applier_tools=[get_profile, get_saved_session],
)
