# Brain router

Always loaded (keep these tiny; caps are enforced by `stats`):
@core/user.md
@core/memory.md

## Routing: read only what the task needs
| Task | Read |
|---|---|
| git: commits, branches, PRs, rebases, history | `topics/git.md` |
| terraform / IaC | `topics/terraform.md` |
| working inside a tracked repo | its AGENTS.md (auto-loaded there), or `/load-project <name>` |
| "what did we do / decide about X?" | `/recall X` (searches past sessions) |
| resuming work, new machine, after compaction | `/load-project <name>` (loads latest checkpoint) |
| near compaction, or "save state" | `/save-state` (files lessons in the project AGENTS.md and topic files) |

Add a row when you add a topic file. Paths are relative to this file's folder.

## Where the brain is
- `<brain>`: on a desktop install, the "Brain repo" path in the global CLAUDE.md. In a cloud or phone session opened on this repo, it's the repo root.
- `<brain-cli>`: on a desktop install, the "Brain CLI" command in the global CLAUDE.md. In a cloud session: `python3 tools/brain.py` from the repo root.

## Memory rules
- Durable fact about the user or how they want you to work → `core/user.md`.
- Lesson or decision **with its why** → the topic or project file it belongs to; only cross-cutting ones go in `core/memory.md`.
- One fact per line: `- YYYY-MM-DD: fact (why)`. Update a line instead of adding a near-duplicate.
- When something important is decided, or before a big context switch: `/checkpoint`.
- If a nudge says a file is over 80% of its cap: `/consolidate`.
- Before writing to the brain, run `<brain-cli> role`. If it says public, write nothing and tell the user: that's the public repo.
- Never store secrets, credentials, tokens, or sensitive work data here. This repo syncs to a remote.
