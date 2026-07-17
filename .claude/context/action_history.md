# action_history.md — codebase change log

> Append-only. Every entry: what changed, why, and (for major/structural
> changes) a short before/after code sketch. Newest at the bottom.
> Entries here originate from [[kanban]] items moved to Done by the
> `context_manager` skill (see [[ctx_mngr_guidebook]]) — don't edit past
> entries, append corrections as new ones if something was wrong.

---

### 2026-07-08/09 — v1 built: `BaseAgent/agent-template/` (class-based pipeline)

Built the original generic agent template per the spec in
`../claude_chat.txt`: scrape → ingest → inform → apply, decoupled via a
hand-rolled SQLite queue + shared datastore (see [[architecture]] #1-3).

- `core/module.py`: `BaseModule` → `ProducerModule` (scraper) /
  `ConsumerModule` (ingester/informer/applier) ABCs — dequeue/handle/ack
  loop lives once in the base class, subclasses implement `handle()` or
  `run_cycle()`.
- `core/rules.py`: JSON-driven `RuleEngine` (`Rule`/`Cond` dataclasses),
  rules declared in `config/{job_finder,ecommerce}_rules.json`.
- `modules/{scraper,ingester,informer,applier}/base_*.py`: per-stage
  subclass base with CSS-selector extraction, hand-written enrich/rank.
- Two example agents: `agents/job_finder/`, `agents/ecommerce/`.
- Smoke-tested manually (dedupe, queue lease/nack/redelivery/ack, rule
  matching) — not committed as an automated test.

### 2026-07-09 — queue lease race condition fixed (still in v1 at this point)

Original `Queue.get()` was SELECT-then-UPDATE under a `threading.Lock` —
only process-local, so 2+ OS processes consuming the same topic could
lease the same message (raised by user asking about multi-instance
distribution). Fixed to a single atomic `BEGIN IMMEDIATE` +
`UPDATE...RETURNING` statement. See [[architecture]] #2 for the exact SQL
and why. Verified manually: 4 concurrent processes, 20 messages, zero
dupes/losses.

### 2026-07-14 — v2 rewrite: `agent-lg/` (LangGraph + LangChain)

Rebuilt the same pipeline on LangGraph, replacing hand-written
extraction/enrichment/ranking/rule-matching code with LLM structured
output + plain Python rule functions. Full rationale and before/after
table in [[architecture]] #4. Net effect: a new agent shrank from "4
subclasses + JSON rules + schemas" to "one file: 2 Pydantic models, 3
prompts, rule functions, applier tools" (`core/spec.py`'s `AgentSpec`).

`core/queue.py` and `core/datastore.py` carried over from v1 unchanged
(including the atomic-lease fix above) — decoupling model (decision #1)
is identical in both versions.

v1 (`BaseAgent/`) kept in the repo for reference, not deleted, not
maintained going forward.

Files touched: `core/{spec,runtime}.py` (new), `graphs/*.py` (new, replace
`modules/*/base_*.py`), `agents/{job_finder,ecommerce}.py` (new, replace
`agents/*/agent.py` + `config/*_rules.json`), `tools/browser.py` (new,
`BROWSER_TOOLS` replaces `modules/applier/base_applier.py`'s hardcoded
flows), `core/{message,queue,datastore}.py` (ported as-is from v1).

### 2026-07-17 — context management system added

Added `.claude/context/{docs,architecture,kanban,action_history,
ctx_mngr_guidebook}.md` and `.claude/skills/context_manager/` skill.
Reason: repo had no standing handoff docs — a new agent had to re-derive
current state, past trade-offs, and open work from source + an ad hoc
`../claude_chat.txt` transcript each time. This entry itself is the
bootstrap; `context_manager` maintains these files going forward (see
[[ctx_mngr_guidebook]]).

---

<!-- New entries appended below by the context_manager skill. Format:

### YYYY-MM-DD — <short title>

<what changed, why, files touched. Include a before/after sketch only for
structural/interface changes (new module, changed core interface, swapped
a backend) — not for routine bugfixes/small features.>
-->
