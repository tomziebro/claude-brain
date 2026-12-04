# claude-brain

A portable, git-backed memory for Claude Code that keeps compaction from losing nuance, keeps sessions light, and moves with you between computers and models. It borrows the best ideas from Hermes-style agent memory (tiny always-loaded core, searchable session archive, size-pressure consolidation, periodic "save anything?" nudges) and keeps everything as plain markdown in your own repo.

Windows-first. Also works on macOS and Linux. Python 3.8+ standard library only; no packages to install.

## How it works

| Layer | What | Cost per session |
|---|---|---|
| Router | `CLAUDE.md`: a table saying which file to read for which task | always loaded, small |
| Core | `core/user.md`, `core/memory.md`, with hard size caps | always loaded, ~3k tokens max |
| Topics / projects | `topics/*.md`, `projects/<name>/AGENTS.md` | loaded only when the task needs them |
| Checkpoints | `checkpoints/<project>/*.md`: decisions, constraints, open threads | injected only after compaction or resume |
| Session archive | SQLite FTS5 index of your Claude Code transcripts (`.local/brain.db`) | zero until you `/recall` |

**Hooks** (added to `~/.claude/settings.json` by the installer):

- **PreCompact** saves a safety-net checkpoint from the transcript (your first request and recent messages verbatim, tasks, files edited) and gives the compaction summarizer instructions to keep constraints, decisions with their why, exact identifiers, and failures.
- **SessionStart** pulls the latest brain from git on startup. After compaction or resume it re-injects the latest checkpoint, so nuance the summary dropped comes back. It also warns when a file is near its cap or a sync failed.
- **SessionEnd** indexes the transcript and commits and pushes the brain in the background.
- **UserPromptSubmit** nudges the agent to `/checkpoint` every N prompts (default 15). It costs a few tokens once per 15 prompts.

**Skills:** `/checkpoint`, `/recall`, `/load-project`, `/consolidate`, `/remember`.

## Install (Windows)

1. Use this repo as a template and create your own **private** copy. GitHub forks of public repos can't be made private, so use **"Use this template"** instead of Fork.
2. Clone it, e.g. `git clone https://github.com/<you>/claude-brain %USERPROFILE%\claude-brain`.
3. Double-click `install.cmd`, or run `powershell -ExecutionPolicy Bypass -File .\install.ps1` from the repo folder. (Running `.\install.ps1` directly fails on downloaded copies because Windows blocks unsigned downloaded scripts.)
4. Restart Claude Code.

On macOS or Linux, run `./install.sh` instead.

The installer is safe to re-run. It:
- adds a marked block to `~/.claude/CLAUDE.md` that imports the router (your existing content is kept);
- links each skill in `skills.txt` into `~/.claude/skills/` (a directory junction on Windows, so no admin rights are needed);
- for each repo in `repos.txt`, creates `projects/<name>/AGENTS.md` and links it into the repo, then adds the links to that repo's `.git/info/exclude` so the repo stays clean;
- merges hooks into `~/.claude/settings.json` (backed up once to `settings.json.bak-brain`);
- indexes your existing transcripts.

The per-repo `AGENTS.md` symlink needs Windows Developer Mode, which lets non-Claude agents read it. Without it, the repo gets a one-line `CLAUDE.md` import instead, which Claude Code still follows.

## Daily use

Mostly nothing: the hooks run on their own. When useful:
- `/checkpoint` after an important decision. It's better than the automatic one because the agent writes the why.
- `/recall terraform state lock` searches every past session.
- `/load-project website` when switching projects or machines.
- `/consolidate` when a nudge says a file is near its cap.

CLI: `python tools/brain.py stats | search | context | checkpoint | projects | sync | index`.

## Moving between computers

The git repo holds the router, core, topics, projects and checkpoints. Search indexes and logs stay in `.local/` on each machine (gitignored). On a new machine: clone, then run the installer. Repo paths that differ per machine go in `repos.local.txt` (same format, gitignored). A `repos.txt` entry with a git URL is cloned automatically if the repo is missing.

## Moving between models

Everything is plain markdown plus a CLI any agent can run from a shell. `AGENTS.md` is the per-repo file several other coding agents read. Point any other tool at `CLAUDE.md` (the router) and `core/`.

## Phone

The Android app doesn't run local hooks. To use your brain on your phone, start a Claude Code cloud session on your private brain repo. Its `CLAUDE.md` loads automatically, and you can ask it to read a project's `AGENTS.md` or latest checkpoint.

## Safety

- The brain syncs to a remote. Never put secrets, credentials, or sensitive work data in it, including in checkpoints, which quote your messages.
- On a machine whose work must not leave it, set `"sync_push": false` in `.local/config.json`, or use a remote your employer approves.

## Config

Defaults are in `config.json`. Override them per machine in `.local/config.json`.

| Key | Default | Meaning |
|---|---|---|
| `nudge_every` | 15 | prompts between checkpoint nudges (0 = off) |
| `checkpoint_keep` | 5 | checkpoints kept per project per kind |
| `inject_max_bytes` | 3000 | max checkpoint text injected after compaction or resume |
| `startup_inject` | `pointer` | `full` injects the checkpoint on every startup |
| `pull_on_start` | true | `git pull` the brain when a session starts |
| `sync_push` | true | commit + push after compaction and at session end |
| `cap_warn` | 0.8 | fraction of a file's cap that triggers a consolidate nudge |

Uninstall the hooks with `python tools/brain.py uninstall`.
