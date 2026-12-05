# Contributing

This started as one person's setup for Claude Code; the goal is for it to work for anyone's.

## Reporting a problem

Open an issue with:
- OS (Windows/macOS/Linux) and Python version (`python3 --version` or `python --version`).
- What you ran and what you expected vs. what happened.
- The relevant lines from `.local/errors.log` or `.local/sync_error.txt`, if any.

## Proposing a change

1. Fork the repo (or branch, if you have push access).
2. Keep `tools/brain.py` stdlib-only — no new pip dependencies. If a feature genuinely needs one, discuss it in an issue first.
3. Test on at least the platform you're changing (Windows paths and macOS/Linux paths diverge in a few places — `tools/brain.py`'s `link_dir`, `install.ps1`, `install.sh`).
4. Update `README.md` and, if relevant, `examples/` to match.
5. Open a PR with what you tested and on what OS.

## Design principles (please keep these)

- **Plain markdown, not a database.** Anyone should be able to read or hand-edit any file here.
- **No required network access.** Installing and running day-to-day must work offline.
- **Hooks never block Claude Code.** Every hook catches its own errors and exits 0; failures go to `.local/errors.log`.
- **Nothing synced by default should be sensitive.** The repo is meant to sync to a remote; don't add features that make that less obvious.

## Project layout

See the table in `README.md` under "How it works." `tools/brain.py` is a single file by design — it's meant to be readable top to bottom, not spread across a package.
