# architecture.md — design decisions & trade-offs

> Explains WHY, not what — read [[docs]] first for current state. Each
> entry: decision, alternatives considered, why this one won, when to
> revisit. Append new entries at the bottom with a date; never delete old
> ones — if a decision gets reversed, add a new entry that supersedes it
> and link back.

---

## 1. Decoupling via queue + datastore, never function calls (v1, kept in v2)

**Decision:** scraper/ingester/informer/applier communicate *only* through
`core/queue.py` messages and `core/datastore.py` rows. No module imports or
calls another module's code directly. Informer → applier is even indirect:
informer writes a `directives` row + queue message; applier picks it up
independently.

**Why:** the user's requirement was to run each stage as its own process
and scale stages independently under load (e.g. many scraper instances,
few applier instances since browsing is slow/expensive). Message-passing
is the only coupling model that allows that without a rewrite later.

**Alternative rejected:** direct function calls between stage classes
(simpler code, faster locally) — rejected because it would require a
rewrite to distribute, and the user explicitly asked about multi-instance
scaling early (see full trade-off discussion in `../claude_chat.txt`).

**Trade-off accepted:** more indirection to read (trace a job through 3
DB tables instead of a call stack), in exchange for free horizontal
scaling per stage today (`python run.py job_finder ingester` × N).

---

## 2. Own SQLite queue, not SQS/Redis/RabbitMQ (v1, kept in v2)

**Decision:** `core/queue.py` is a hand-rolled topic queue on SQLite:
at-least-once delivery, visibility timeout, retry with backoff via
`nack(delay=...)`, dead-letter (`topic + ".dlq"`) after `max_attempts`.

**Why:** user explicitly asked for "not SQS, just my own queue" — wanted
zero external infra for a single-machine personal-scale agent (no broker
to run/pay for). SQLite is already a dependency-free file.

**Critical fix applied (2026, during v1→v2 rewrite):** the original lease
was SELECT-then-UPDATE guarded by a `threading.Lock` — only safe *within
one process*. Two OS processes polling the same topic could lease the same
row. Fixed to a single atomic statement:

```sql
BEGIN IMMEDIATE;
UPDATE messages SET attempts=attempts+1, visible_at=?
WHERE id = (SELECT id FROM messages WHERE topic=? AND visible_at<=? AND attempts<? ORDER BY created_at LIMIT 1)
RETURNING body, attempts;
COMMIT;
```

Tested manually: 4 concurrent processes draining 20 messages, zero
duplicates, zero losses (per chat log; not a committed automated test —
see [[kanban]]).

**When to revisit:** multi-*host* deployment. SQLite is one file on one
machine — reimplement `put/get/ack/nack` on Postgres (`SELECT ... FOR
UPDATE SKIP LOCKED`) or Redis streams. The `Queue` interface (5 methods)
was kept small specifically so this swap touches only `core/queue.py`,
zero changes to `graphs/*` or `agents/*`.

---

## 3. Datastore: schema-per-agent, one generic interface (v1, kept in v2)

**Decision:** `Datastore` exposes 5 methods only — `insert/get/update/
query/exists`. Every collection is `id, data(JSON), created_at, updated_at`
+ real columns for whatever fields a `Schema(indexed=[...])` declares.
Agents register their own schemas (`items`, `reports`, `directives` are
generic; `ecommerce` adds `orders` on top).

**Why:** every agent has different item/report shapes (a job vs. a
product), but the pipeline code (`graphs/*.py`) must stay agent-agnostic.
A fixed 5-method interface + free-form JSON `data` column means new
agents never touch `core/`, only declare fields they want indexed for
`query()`.

**Trade-off accepted:** `query()` only filters on `indexed` columns
(exact match, no joins, no OR) — a deliberately small feature set to keep
the interface swappable. If an agent needs richer queries, hydrate more
into `data` and filter in Python, or add the field to `indexed`.

**When to revisit:** moving off SQLite to Postgres/Mongo. Reimplement
`Datastore`'s 5 methods against the new backend — no changes needed in
`graphs/*` or `agents/*`, they only call the interface. This is the
canonical "swap the datastore" example referenced in the module
docstring.

---

## 4. v1 → v2 rewrite: LangGraph/LangChain replaces hand-written pipeline code (2026)

**Decision:** replaced `BaseAgent/agent-template/` (class-based: `BaseModule`
→ `ProducerModule`/`ConsumerModule` ABCs, `core/rules.py` JSON-driven
`RuleEngine`, per-stage `modules/{scraper,ingester,informer,applier}/base_*.py`
subclasses, CSS-selector `extract()`) with this repo (`agent-lg/`):
`graphs/*.py` (4 generic LangGraph `StateGraph`s) + `core/spec.py`
(`AgentSpec` dataclass) + `agents/*.py` (one file per agent: 2 Pydantic
models, 3 prompts, rule functions, applier tools).

**v1 stays in the repo** at `../BaseAgent/` for reference/rollback. Not
maintained — do not add features there; port to v2 instead.

**Why, stage by stage:**

| Stage | v1 approach | v2 approach | Why v2 |
|---|---|---|---|
| Scraper | Per-site CSS selectors in `extract()` | `llm.with_structured_output(spec.item_model)` | New site = edit a Pydantic model + one prompt line, not write/maintain selectors that break when a site's markup changes |
| Ingester | Hand-written `enrich()` / `build_report()` parsing | ReAct agent (if `enrich_tools` set) or single structured LLM call, forced into `report_model` | Parsing logic (e.g. "posted 2 days ago" → `posted_days_ago: int`) is exactly what LLMs are reliable at and CSS/regex is brittle at |
| Informer | `core/rules.py` — `Rule`/`Cond` dataclasses loaded from `config/*_rules.json` | Rank via LLM structured `Ranking`; rules are **plain Python functions** `report_dict -> list[str]` in the agent file | JSON rule DSL (`Cond(field, op, value)`) needed its own mini-interpreter and IDE support for zero benefit over reading a 3-line Python function; conditions worth encoding declaratively (dotted-path field, `>=`, `contains`...) are exactly what a function body expresses more directly |
| Applier | Subclass with per-site hand-written browser flows, `Vault` class | `create_react_agent` + `BROWSER_TOOLS` (7 generic `@tool`s: open/read/click/type/upload/save_session/close) + agent-specific tools | One ReAct agent replaces N per-site flows; the agent decides the click/type sequence at runtime instead of it being hardcoded, so new sites/forms don't need new code — only new tools if a new *capability* (not flow) is needed |

**What did NOT change (deliberately):** `core/queue.py` and
`core/datastore.py` are untouched — LangGraph orchestrates *within* a
stage (a graph run), it doesn't do cross-process work distribution. The
scale-out story (decision #1) is identical in v1 and v2.

**Trade-off accepted:** LLM calls on every scraped page/item cost tokens
and add latency, vs. free/instant CSS parsing. Mitigations noted in
[[docs]] and original recommendation: cap `html[:120_000]` (already done
in `graphs/scraper.py`), pre-strip boilerplate, or hybridize — keep
selectors for a few high-volume stable sites, LLM extraction for
long-tail/changing ones. Not implemented; revisit if scraping volume
makes token cost material.

**Correctness note:** LLM ranking (`Ranking` in `core/spec.py`) is
non-deterministic across runs on the same report — acceptable for "score
this job 0-100" (inherently fuzzy), would NOT be acceptable if any
downstream logic needed the exact same report to always get the exact
same score/category (e.g. dedup-by-score). No such logic exists today.

---

## 5. Applier ends with `DONE`/`NEEDS_HUMAN`, never guesses (v1, kept in v2)

**Decision:** the applier ReAct agent's prompt (`graphs/applier.py`)
hard-requires it to end every run with either `DONE <summary>` or
`NEEDS_HUMAN <reason>`, and explicitly forbids inventing credentials or
personal data — it must fetch them via tools (`get_profile`,
`get_saved_session`).

**Why:** the applier acts autonomously on the user's behalf (submitting
job applications, taking customer orders) — irreversible or
externally-visible actions. Auto-applying on LinkedIn/Naukri and
programmatic WhatsApp both brush against platform ToS; escalating
ambiguity to a human instead of guessing is a safety valve, not just UX.
`directive.status` becomes `needs_human` (not silently `failed`) so a
human review queue is just `datastore.query("directives", {"status":
"needs_human"})`.

**When to revisit:** if directives need auto-retry-after-human-fix, add a
`retry` status transition (queue `get()`/dead-letter logic already
supports attempts — the directive state machine doesn't reuse it today,
worth checking before building a separate retry path).

---

<!-- Append new decisions below this line. Format:

## N. <short decision title> (<date>)

**Decision:** ...
**Why:** ...
**Alternative(s) rejected:** ...
**Trade-off accepted:** ...
**When to revisit:** ...
-->
