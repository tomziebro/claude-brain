---
name: recall
description: Search past Claude Code sessions (full-text index) for what was said, decided, or tried. Use when the user asks "what did we do/decide about X", references earlier work, or when context from a past session would help.
---
1. Run `<brain-cli> search "<keywords>" -n 8` (Brain CLI command is in your global CLAUDE.md). Add `--project <name>` to narrow. Use 2-4 distinctive keywords, not a sentence.
2. Each hit starts with `#<id>`. For surrounding messages: `<brain-cli> context <id> -k 3`.
3. Also check checkpoints: `<brain-cli> checkpoint list --project <name>`.
4. Answer from what you found and say which session/date it came from. If nothing matches, say so; don't guess.
