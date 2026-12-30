---
name: save-state
description: Save what this session learned before it's lost... project lessons to the project's AGENTS.md in the brain, everything else to the topic file it belongs to (git, terraform, gotchas...). Use when the user says save state, when a brain nudge asks, near compaction, or right after compaction when the hook asks.
---
0. Run `<brain-cli> role`. If it prints public, stop: this is the public repo and nothing is saved there. Tell the user in one line.
1. Find the project: run `<brain-cli> projects` and match the repo you're in (`<brain-cli>` and `<brain>` are defined in the brain router). Not tracked? Ask whether to add it to `repos.txt`. Never write to the repo's own committed files.
2. List what this session learned that a later session would need: decisions with their why, constraints in the user's words, gotchas, commands that worked. Skip anything the code or git history already shows. After a compaction, work from the summary and the latest safety-net checkpoint (`<brain-cli> checkpoint show`).
3. Sort each line by topic. Never write to the router CLAUDE.md.
   - this project only → `<brain>/projects/<name>/AGENTS.md`. Write the brain's copy, never through the repo's AGENTS.md link.
   - a topic with its own file → that rule or skill (`.claude/rules/<topic>.md`, `.claude/skills/<topic>/SKILL.md`, or `topics/<topic>.md` in older brains).
   - something that trips the user up, in any project → `<brain>/.claude/rules/gotchas.md`.
   - about the user → `<brain>/core/user.md`.
   - nothing fits → a new `.claude/rules/<topic>.md` (with `paths:` if it's about a file type) or `.claude/skills/<topic>/SKILL.md`, with `cap:` frontmatter.
4. Write `- YYYY-MM-DD: fact (why: reason)`. Update a line on the same subject instead of adding a near-copy.
5. Never store secrets, credentials, tokens, or sensitive work data.
6. Run `<brain-cli> stats`. If a file shows `!!`, run /consolidate.
7. Run `<brain-cli> sync`. The secret scan runs first and blocks the push if it finds anything.
8. Reply in one or two lines: how many lines went where. Nothing else.
