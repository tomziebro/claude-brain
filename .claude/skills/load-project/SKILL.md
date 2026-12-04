---
name: load-project
description: Load a project's brain (its AGENTS.md plus latest checkpoint). Use when the user says load/switch to/resume a project, after moving to another computer, or when working on a project from outside its repo.
---
1. If no name given: run `<brain-cli> projects` and ask which (or pick the obvious one).
2. Read `<brain>/projects/<name>/AGENTS.md` (`<brain>` is defined in the brain router).
3. Run `<brain-cli> checkpoint show --project <name>` and read it.
4. Reply with 3-5 lines: what the project is, where it stands, the next open thread. Nothing else.
