---
name: remember
description: Save a durable fact, preference, lesson, or decision to the right brain file. Use when the user says remember/note/save this, or states a lasting preference or rule.
---
0. Run `<brain-cli> role`. If it prints public, stop: this is the public repo and nothing is saved there. Tell the user in one line.
1. Pick the file using the routing rules in the brain's CLAUDE.md (user fact → core/user.md; project fact → projects/<name>/AGENTS.md; topic rule → topics/<topic>.md; cross-cutting lesson → core/memory.md).
2. If a line on the same subject exists, update it. Otherwise append `- YYYY-MM-DD: <fact> (why: <reason>)`. Use the user's words.
3. Never store secrets, credentials, or sensitive work data.
4. If `<brain-cli> stats` flags the file `!!`, run /consolidate.
5. Run `<brain-cli> sync`. Confirm in one line what was saved and where.
