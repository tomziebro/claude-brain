---
name: checkpoint
description: Save the session's important state (decisions, constraints, open threads) to the brain so compaction or a machine switch can't lose it. Use when the user says checkpoint/save state, when a brain nudge asks, after a key decision, or before a big context switch.
---
1. Get the target path: run `<brain-cli> checkpoint new` (the Brain CLI command is in your global CLAUDE.md). It prints a file path for the current project.
2. Write the checkpoint there with the Write tool. Max ~40 lines. Omit empty sections:

```
# Checkpoint: <project>: <one-line goal>
## Decisions
- <decision> (why: <reason>; rejected: <alternative, why>)
## Constraints (user's exact words)
- "<quote>"
## State
- Done: ... / In progress: ... / Files: <paths>
## Open threads
- <next step or unanswered question>
## Gotchas
- <what failed and why, so it isn't retried>
```

Rules: quote the user's constraints verbatim. Keep exact identifiers (paths, names, versions, numbers, commands). No narration.

3. Promote anything durable beyond this task: add one line to the project's AGENTS.md, a topic file, or `core/memory.md` (see the router).
4. Run `<brain-cli> sync`.
