# Generic Agent Template — LangGraph + LangChain edition

Same pipeline (scrape → report → inform → act), same queue decoupling —
but agent-specific *code* is replaced by **Pydantic schemas + prompts + rules**.

## Why this version is simpler to change
| Before (from scratch)                  | Now (LangGraph/LangChain)                       |
|----------------------------------------|-------------------------------------------------|
| CSS selectors per site in `extract()`  | `item_model` (Pydantic) + extract prompt — LLM structured output |
| Hand-written `enrich()`/`build_report()` | `report_model` + enrich prompt (+ optional tools → ReAct agent) |
| `rank()`/`categorize()` code           | one rank prompt → structured `Ranking`          |
| JSON rule engine                       | plain Python functions: `def hot_job(r): ...`   |
| Applier subclass with per-site flows   | prebuilt ReAct agent + browser tools + your `@tool`s |
| New agent = 4 subclasses + schemas     | New agent = **one file** (`agents/<name>.py`)   |

## Layout
```
core/     queue (atomic cross-process lease), datastore, AgentSpec, runtime
graphs/   4 generic LangGraph graphs: scraper, ingester, informer, applier
tools/    browser.py — stealth Playwright fetch + @tool set for the applier
agents/   job_finder.py, ecommerce.py — one AgentSpec file each
run.py    worker loops: pop queue message → graph.invoke(...)
```

## Run
```bash
pip install -r requirements.txt && playwright install chromium
export ANTHROPIC_API_KEY=...            # or MODEL="openai:gpt-4o" + that key
python run.py job_finder all            # dev
python run.py job_finder ingester       # prod: one process per stage, scale N instances
```

## New agent checklist (one file)
1. Two Pydantic models: what to extract, what the report looks like.
2. Three prompts: extract / enrich / rank.
3. Rules: plain functions `report_dict -> ["notify:urgent", "directive:apply", "tag:x"]`.
4. `render(report, urgency)` for alert text.
5. Applier prompt + `@tool`s it may use (vault, save_order, whatsapp_send...).
6. `SPEC = AgentSpec(...)` — register nothing else; `run.py agents.<name>` finds it.

## Decoupling (unchanged from before, one fix applied)
Graphs never call each other — only queue messages + datastore rows connect
stages; informer→applier still goes through directive records. The queue
lease is now a single atomic `UPDATE ... RETURNING` in `BEGIN IMMEDIATE`,
so multiple worker processes per topic are safe on one machine. For
multi-host, swap Queue/Datastore internals (same 4/5 method interfaces).

## Notes
- LangSmith tracing works out of the box (`LANGSMITH_TRACING=true`) — useful
  for debugging prompt/extraction quality per stage.
- LLM extraction on every page costs tokens; cap `html[:120k]`, or pre-strip
  boilerplate, or fall back to selectors for very high-volume scraping.
- Applier ends with `DONE`/`NEEDS_HUMAN`; anything ambiguous escalates to you.
- Same ToS caution: prefer official APIs (WhatsApp Business API), low rates.
