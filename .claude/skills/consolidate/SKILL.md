---
name: consolidate
description: Shrink brain files that are near their size cap by merging related lines and dropping stale ones. Use when a brain nudge reports a file over 80% of its cap, or when the user asks to clean up or consolidate memory.
---
0. Run `<brain-cli> role`. If it prints public, stop: this is the public repo and nothing is saved there. Tell the user in one line.
1. Run `<brain-cli> stats`. Work only on files flagged `!!`.
2. For each: run `<brain-cli> dedupe <file>` (removes exact duplicates), then rewrite the file:
   - Merge lines about the same subject into one; keep the newest date.
   - Drop lines that a newer line supersedes or that no longer apply.
   - Keep every "why". Never drop a user-stated constraint unless the user superseded it.
   - Move project-specific lines out of `core/` into the project's AGENTS.md.
   - Target <= 60% of cap. Keep the frontmatter unchanged.
3. Show the user a short summary: lines merged, dropped, moved.
4. Run `<brain-cli> sync`.
