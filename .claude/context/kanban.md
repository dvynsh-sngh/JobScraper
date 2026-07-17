# kanban.md — task tracker

> Live status of work on this codebase. Update as you start/finish tasks —
> see [[ctx_mngr_guidebook]]. When a task moves to Done, leave it here
> until the `context_manager` skill runs, which moves it into
> [[action_history]] with the reasoning/diff summary and removes it from
> this file. Don't hand-copy into action_history yourself — that's the
> skill's job, to keep one place that does the moving.

## Backlog

- [ ] Wire `job_finder.crawl_targets` to real job board URL(s) — currently
      empty list, scraper has nothing to crawl. (`agents/job_finder.py`)
- [ ] Wire `ecommerce.crawl_targets` to real listing page URL(s) — same
      issue. (`agents/ecommerce.py`)
- [ ] Wire `lookup_hr_contact` to SignalHire or Apollo.io API — currently
      a stub returning "not found". (`agents/job_finder.py`)
- [ ] Register real notifier channels (`urgent`, `whatsapp`, etc.) in
      `Runtime.build()` / `run.py` — only `default` (print) exists today,
      so `notify:urgent` and `notify:whatsapp` rule actions silently fall
      back to console print.
- [ ] Build the WhatsApp inbound webhook that creates `take_order`
      directives for the ecommerce sales-agent applier — referenced in
      `agents/ecommerce.py`'s docstring/applier_prompt, doesn't exist yet.
- [ ] `config/vault.json` (real profile + session paths) is gitignored and
      not present — needed before running `job_finder applier` for real.
- [ ] No automated tests in this repo. At minimum: queue lease/ack/nack
      concurrency test (the atomic-lease fix in [[architecture]] #2 was
      only manually verified), datastore dedupe/query test.
- [ ] Delete orphaned `storage/t_q.db-shm` / `storage/t_q.db-wal` (leftover
      from a manual local run, no agent named `t_q` — see [[docs]]) once
      confirmed nothing depends on them.
- [ ] Decide on `.gitignore` for `agent-lg/` — `__pycache__/`, `storage/*.db*`
      currently untracked/uncommitted ad hoc; no `.gitignore` file exists
      in `agent-lg/` itself (repo root has an untracked one one level up).

## In Progress

*(none)*

## Done (pending move to action_history.md)

- [x] 2026-07-17 — Read full codebase, wrote `.claude/context/{docs,
      architecture,kanban,action_history,ctx_mngr_guidebook}.md` and
      `.claude/skills/context_manager/` for agent handoff continuity.
      Reason: user requested a context-management system so future agents
      get clean state without re-deriving it from source + old chat logs.
