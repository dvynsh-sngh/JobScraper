---
name: context_manager
description: >
  Reconciles .claude/context/*.md after work is done: moves completed items out of
  kanban.md's Done section into action_history.md (with reason + files touched), keeps
  docs.md in sync with current codebase state, and checks whether architecture.md needs
  a new decision entry. Use when the user says "update context", "sync the context files",
  "run context manager", invokes /context_manager, or at the end of a work session where
  kanban.md has items sitting in Done. Also good practice to run proactively right after
  finishing any nontrivial task in this repo.
---

Reconcile `.claude/context/*.md` so they reflect current reality. This
skill is the only thing that should write to `action_history.md` — see
`.claude/context/ctx_mngr_guidebook.md` for the full file-by-file contract
before making changes if you haven't read it this session.

## What this skill does, in order

1. **Read `kanban.md`.** Look at the "Done (pending move to
   action_history.md)" section.
2. **For each Done item:**
   - Write a corresponding dated entry into `action_history.md`, appended
     at the bottom above the trailing HTML comment. Include: what
     changed, why (pull from the conversation/task context — don't
     invent a reason if none is evident, ask instead), files touched.
     Add a before/after sketch only if the change was structural (new
     interface, swapped a backend, changed a cross-cutting pattern) —
     skip it for routine fixes.
   - Remove that item from `kanban.md`'s Done section once it's safely in
     `action_history.md`.
3. **Check `docs.md` against the actual repo state:**
   - Any new/renamed/deleted files that should appear in the layout
     table?
   - Any "Known gaps" entries that got closed by this session's work?
     Remove them.
   - Any new gaps introduced? Add them.
   - Do the run commands still work as documented?
4. **Check whether `architecture.md` needs an entry.** Only if this
   session made a non-obvious design choice (new pattern, rejected an
   alternative, changed a core interface) that isn't already captured.
   Routine changes (bugfixes, filling in a stub with the obviously
   intended implementation) don't need an entry. If genuinely unsure,
   err toward adding a short entry — cheap to write, expensive to
   reconstruct later.
5. **Check `kanban.md`'s Backlog** for anything the session's work
   surfaced (new TODOs discovered, follow-ups mentioned but not done) and
   add them if missing.

## What this skill does NOT do

- Does not touch code.
- Does not decide what counts as "done" — that's set by kanban.md's state
  when this skill is invoked, not by re-deriving it from git.
- Does not rewrite `ctx_mngr_guidebook.md` — that file describes the
  workflow itself and changes rarely, on explicit request only.
- Does not duplicate `git log`/`git diff` output into these files — link
  to what git already tells you (commit hash if useful), write only what
  git can't: motivation, alternatives rejected, trade-offs.

## Output

After reconciling, report a short summary: how many kanban items moved,
whether docs.md or architecture.md changed, and anything left ambiguous
(e.g. a Done item with no clear "why" — flag it, don't guess).
