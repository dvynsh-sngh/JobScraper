# ctx_mngr_guidebook.md — how to use `.claude/context/`

> Read this if you're a new agent picking up work on `agent-lg` and don't
> know where to start, or if you're unsure when/how to update these files.

## The five files and their jobs

| File | Answers | Update when |
|---|---|---|
| [[docs]] | "What does this codebase currently look like / how do I run it?" | Any time code structure, run commands, or a "known gap" changes |
| [[architecture]] | "Why is it built this way, what else was considered?" | Any time you make (or reverse) a non-obvious design choice |
| [[kanban]] | "What's left to do, what's in progress, what just finished?" | Continuously while working — this is your scratch tracker |
| [[action_history]] | "What changed in the past, and why, in order?" | Only via the `context_manager` skill (below) — not by hand |
| ctx_mngr_guidebook.md (this file) | "How do these four fit together?" | Rarely — only if the workflow itself changes |

## Reading order for a fresh agent

1. **`docs.md`** — get current state first. Don't touch code until you've
   read this.
2. **`architecture.md`** — before changing anything non-trivial, check if
   there's already a documented decision + trade-off in this area. If
   you're about to re-decide something already decided, the "why" here
   should tell you whether circumstances changed enough to justify it.
3. **`kanban.md`** — see what's already known-broken/in-flight before you
   go rediscover it.
4. **`action_history.md`** — only when you need the *sequence* of past
   changes (e.g. "when did the queue lease fix land, what did it replace")
   — skim it, don't read start to finish every time.

## The work loop

1. Pick/receive a task. If it's not already in [[kanban]] Backlog, add it.
2. Move it to **In Progress** when you start.
3. Do the work.
4. Mark it done in kanban (checkbox `[x]`, dated) under **Done (pending
   move to action_history.md)** — don't write to `action_history.md`
   yourself.
5. If the change was structural/non-obvious (new interface, swapped a
   backend, changed a pattern), add a dated entry to [[architecture]]
   yourself, inline, in the same session — don't defer this to the skill.
   The skill moves *what happened*; you're responsible for capturing
   *why* while it's fresh.
6. Update [[docs]] if the change affects current state (new file, new
   run step, a gap that's now closed, a new gap introduced).
7. Invoke the `context_manager` skill (`.claude/skills/context_manager/`)
   to reconcile: it reads kanban's Done section, writes matching entries
   into `action_history.md`, and clears them out of kanban. Do this at
   the end of a work session, or whenever kanban's Done section is
   getting long — not necessarily after every single task.

## Conventions

- **Cross-links:** `[[name]]` refers to another file in this directory by
  its basename without extension (e.g. `[[architecture]]` = `architecture.md`).
  It's fine for a link to point at something not yet written — that's a
  marker for "worth writing," not an error.
- **Dates:** always absolute (`2026-07-17`), never relative ("yesterday",
  "last week") — these files outlive the conversation they were written in.
- **Don't duplicate git history.** `action_history.md` is for *why*,
  narrative, and cross-references between decisions — `git log`/`git
  blame`/`git show` are authoritative for *what* changed line-by-line.
  If you just want a diff, use git; write here only what git can't tell
  you (motivation, alternatives rejected, trade-off accepted).
- **Don't duplicate code.** These files describe structure and reasoning,
  not implementation — if a description would go stale the moment
  someone renames a function, either don't include that level of detail
  or accept it needs updating alongside the rename.
- **Keep `docs.md` short enough to read in one sitting.** If it's
  ballooning, that's a sign detail belongs in `architecture.md` (reasoning)
  or should just be deleted (redundant with reading the code).
