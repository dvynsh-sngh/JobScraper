# docs.md — current state of the codebase

> Read this first. Last updated: 2026-07-17. Keep this file in sync with
> reality — when you change code, update the relevant section here in the
> same session. See [[ctx_mngr_guidebook]] for the update workflow.

## What this project is

`agent-lg` is a **generic agent template**: scrape → ingest/enrich → rank &
notify → act, built on LangGraph + LangChain. A new agent is *one Python
file* under `agents/` (Pydantic schemas + prompts + rule functions), not new
pipeline code. Two example agents ship: `job_finder` and `ecommerce`.

This is v2. v1 (hand-rolled, no LangGraph) lives at `../BaseAgent/` in the
same repo root, kept for reference only — not maintained, do not edit it.
See [[architecture]] for why v2 replaced it.

## Pipeline

```
scraper ──(raw_items queue)──> ingester ──(reports queue)──> informer ──(directives queue)──> applier
  fetch+LLM-extract              LLM enrich into              LLM rank +           ReAct agent, browser
  -> items table                 report_model                 rule functions       tools, writes DONE/
                                  -> reports table              -> notify/          NEEDS_HUMAN
                                                                  directive/tag
```

Stages never call each other directly. The only connective tissue is
`core/queue.py` (SQLite queue, topics) and `core/datastore.py` (SQLite,
schema-per-agent). This is deliberate — see [[architecture]] "decoupling".

## Layout

| Path | Role |
|---|---|
| `core/spec.py` | `AgentSpec` — the one dataclass every agent fills in. Also `Ranking` (informer's structured-output contract). |
| `core/runtime.py` | `Runtime.build(spec)` — wires store + queue + notifiers for one agent; `make_llm()` — provider-agnostic LLM factory via `MODEL` env var. |
| `core/datastore.py` | `Datastore` — 5-method interface (insert/get/update/query/exists) over SQLite. `Schema` declares a collection + indexed/unique fields. |
| `core/queue.py` | `Queue` — SQLite topic queue, at-least-once, atomic cross-process lease (`BEGIN IMMEDIATE` + `UPDATE...RETURNING`), visibility timeout, dead-letter after `max_attempts`. |
| `core/message.py` | `Message` envelope — topic/payload/id/attempts/source. |
| `graphs/scraper.py` | `plan → fetch → extract(LLM) → ingest`, loops over `spec.targets()`. Extraction = `llm.with_structured_output(spec.item_model)`. |
| `graphs/ingester.py` | `load → enrich(LLM, ReAct if `enrich_tools` set) → store_report`. Forces output into `spec.report_model`. |
| `graphs/informer.py` | `load → rank(LLM, structured `Ranking`) → rules(plain fns) → dispatch(notify/directive/tag)`. |
| `graphs/applier.py` | `create_react_agent` with `BROWSER_TOOLS + spec.applier_tools`. Directive state machine `pending → in_progress → done/failed/needs_human`. |
| `tools/browser.py` | `fetch_html()` (one-shot stealth Playwright fetch for scraper) + 7 `@tool`-wrapped persistent-session browser actions for the applier ReAct agent. |
| `agents/job_finder.py` | Job/JobReport schemas, hot_job/good_backend_fit/referral_available rules, resume-upload applier. |
| `agents/ecommerce.py` | Product/ProductReport schemas, good_margin rule, sales-agent applier with `save_order`. |
| `run.py` | Entry point: `python run.py <agent> <scraper\|ingester\|informer\|applier\|all>`. One process per stage for horizontal scale, or `all` for dev. |
| `config/vault.example.json` | Template for `config/vault.json` (gitignored, not present) — profile + saved browser sessions the applier reads via agent-specific `@tool`s (`get_profile`, `get_saved_session`). |

## Running it

```bash
pip install -r requirements.txt && playwright install chromium
export ANTHROPIC_API_KEY=...        # or MODEL="openai:gpt-4o" + that provider's key
cp config/vault.example.json config/vault.json   # fill in real profile, not committed
python run.py job_finder all        # dev: all 4 stages in one process
python run.py job_finder ingester   # prod: one process per stage, scale N per topic
```

`LANGSMITH_TRACING=true` traces every stage's LLM calls — useful while
tuning extract/enrich/rank prompts.

## Known gaps / not-yet-wired (check [[kanban]] before assuming these are done)

- `job_finder.crawl_targets` and `ecommerce.crawl_targets` are both **empty
  lists** — the scraper graph runs but has nothing to crawl until you fill
  these in `agents/*.py`.
- `lookup_hr_contact` (job_finder enrich tool) is a stub, returns
  "not found" — not wired to SignalHire/Apollo yet.
- `rt.notifiers` only has a `"default"` (print) channel registered in
  `Runtime.build`. Rules reference `notify:urgent` (job_finder) and
  `notify:whatsapp` (ecommerce) — those channels don't exist yet, so
  `rules.py`/`dispatch()` falls back to `default` silently
  (`rt.notifiers.get(arg) or rt.notifiers.get("default")` in
  `graphs/informer.py`). Not a bug, just unfinished: pass a real
  `notifiers` dict into `Runtime.build()` to wire WhatsApp/email/etc.
- ecommerce's `applier_prompt` assumes a `take_order` directive gets created
  by "your WhatsApp inbound webhook" — that webhook doesn't exist in this
  repo. Directives currently only get created by informer rules
  (`directive:<intent>` actions), not by inbound messages.
- No automated tests in `agent-lg/`. (v1/`BaseAgent` chat log claims a
  smoke test was run manually — not committed as a script, and doesn't
  apply to this LangGraph rewrite.)
- `storage/t_q.db-shm` / `storage/t_q.db-wal` in the repo are leftover
  WAL files from a manual local run (no agent is named `t_q` — `Runtime`
  always names DB files after `spec.name`). Orphaned, safe to delete,
  not read by any code path.
- Single-machine only: SQLite `Queue`/`Datastore`. Multi-host needs a
  reimplementation behind the same interfaces — see [[architecture]].

## Where to look for "why", not just "what"

Design trade-offs and the v1→v2 rewrite rationale are in
[[architecture]], not here. This file is state; that file is reasoning.
