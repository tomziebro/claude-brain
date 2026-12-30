# claude-brain

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue)
![Platform](https://img.shields.io/badge/platform-windows%20%7C%20macos%20%7C%20linux-lightgrey)
![Dependencies: none](https://img.shields.io/badge/dependencies-stdlib%20only-brightgreen)

A portable, git-backed memory for Claude Code. It keeps compaction from losing nuance, keeps sessions light, and goes with you between computers and your phone. See [Compatibility](#compatibility) for how far it reaches beyond Claude Code.

It borrows the best ideas from Hermes-style agent memory: a tiny always-loaded core, a searchable session archive, size-pressure consolidation, and periodic "save anything?" nudges. Everything stays plain markdown in a repo you own.

Windows-first; also macOS and Linux. Python standard library only; nothing to install.

**New here?** Read [examples/walkthrough.md](examples/walkthrough.md) first. It shows a full day with real output.

## Requirements

- [Claude Code](https://code.claude.com) (desktop CLI; on Windows it uses Git Bash)
- Python 3.8+ (on Windows, from python.org with "Add python.exe to PATH" ticked)
- Git, and a GitHub account for syncing
- For phone use: the Claude app (iOS or Android)

## How it works

| Layer | What | Cost per session |
|---|---|---|
| Router | `CLAUDE.md`: which file to read for which task | always loaded, small |
| Core | `core/user.md`, `core/memory.md`, hard size caps | always loaded, ~3k tokens max |
| Topics / projects | `topics/*.md`, `projects/<name>/AGENTS.md` | only when the task needs them |
| Checkpoints | `checkpoints/<project>/*.md`: decisions, constraints, open threads | injected only after compaction or resume |
| Session archive | SQLite FTS5 index of your Claude Code transcripts (`.local/brain.db`) | zero until you `/recall` |

**Hooks:**
- **PreCompact** saves a safety-net checkpoint from the transcript and tells the summarizer to keep constraints, decisions with their why, exact identifiers, and failures.
- **SessionStart** pulls the latest brain. After compaction or resume it re-injects the latest checkpoint.
- **Stop** pushes brain changes at the end of any turn that changed them.
- **SessionEnd** indexes the transcript and syncs.
- **UserPromptSubmit** nudges a `/checkpoint` every 15 prompts.

**Skills** (in `.claude/skills/`): `/checkpoint`, `/recall`, `/load-project`, `/consolidate`, `/remember`, `/save-state`.

## Install

1. Create your own **private** copy: **Use this template → Create a new repository → Private**. GitHub forks of public repos can't be made private, so use the template button rather than Fork.
   Then, in your copy, set `"sync_push": true` in `config.json`, put the word `private` in `BRAIN_ROLE`, and commit both. This template ships as public with sync off, so a session opened on the public repo saves nothing to it.
2. Clone it, e.g. to `C:\Users\<you>\claude-brain`.
3. **Windows:** double-click `install.cmd`. Running `.\install.ps1` directly fails on downloaded copies, because Windows blocks unsigned downloaded scripts. **macOS/Linux:** `./install.sh`.
4. Restart Claude Code.

The installer is safe to re-run. It:
- writes a marked block into `~/.claude/CLAUDE.md` that imports the router (your own content there is kept);
- links each skill in `skills.txt` into `~/.claude/skills/` (directory junctions on Windows, so no admin rights are needed);
- creates `projects/<name>/AGENTS.md` for each repo in `repos.txt`, links it into the repo, and adds the links to that repo's `.git/info/exclude` (not `.gitignore`), so the repo stays clean;
- merges hooks into `~/.claude/settings.json` (backed up once to `settings.json.bak-brain`);
- indexes your existing transcripts.

## Check that it's working

1. `python tools/brain.py stats` lists your files and sizes and ends with `index: N messages (fts5)`.
2. In Claude Code, run `/checkpoint`. A new file appears under `checkpoints/`, and a commit appears on GitHub within a few seconds.
3. Run `/recall checkpoint`. It finds the checkpoint under "notes".
4. `.local/errors.log` should be absent or empty. Hooks never block Claude Code; they log there instead.

## Daily use

Mostly nothing: the hooks run on their own. When useful:
- `/checkpoint` after an important decision. It's better than the automatic one because the agent writes the why.
- `/recall terraform state lock` searches past sessions and the synced notes.
- `/load-project website` when switching projects, machines, or devices.
- `/remember always use --force-with-lease` saves a durable rule to the right file.
- `/consolidate` when a nudge says a file is near its cap.

Content examples: [examples/](examples/).

## Phone and other devices

There are two ways to use the brain from the Claude app:

| | Remote Control | Cloud session on your brain repo |
|---|---|---|
| What it is | Your phone steers the Claude Code session running on your PC | Claude Code runs in Anthropic's cloud on a clone of your brain repo |
| Start it | On the PC, `/remote-control` in a session, or turn on "Enable Remote Control for all sessions" in `/config`. Then open the session in the app | App → **Code** tab → new session → pick your brain repo |
| Brain features | All of them: it's your PC | Router, core, skills, and checkpoints; hooks run from the repo's `.claude/settings.json` |
| Needs | PC on and online | Nothing on the PC |
| Best for | Continuing real work on your repos | Notes, planning, recall, and checkpoints when the PC is off |

In a cloud session, the brain's own `.claude/settings.json` hooks run only when `CLAUDE_CODE_REMOTE=true`, so they never double-fire on your PC. Changes there are pushed straight to `main`, and your PC pulls them at its next session start. Cloud sessions can't see your PC's search index, so `/recall` there searches only the synced notes.

Cloud sessions load a repo's hooks only when the session has **one** repository. Open the brain repo on its own.

## Moving between computers

Git holds the router, core, topics, projects, and checkpoints. The search index and logs stay in `.local/` on each machine. On a new machine, clone and run the installer. Paths that differ per machine go in `repos.local.txt` (gitignored). A `repos.txt` entry with a git URL is cloned automatically if the repo is missing.

## Compatibility

The content and the automation are separate, and they travel differently.

**Portable as-is, no changes needed:**
- The markdown itself: `CLAUDE.md`, `core/`, `topics/`, `checkpoints/`. Any tool that can read files can read these.
- `projects/<name>/AGENTS.md`. This is the same filename other coding agents (OpenAI's Codex CLI, Cursor, and others) already look for in a repo, so a project brain written here is already usable there.
- `tools/brain.py`, a stdlib CLI. Any agent with shell access can run `search`, `checkpoint new`, `stats`, etc. directly, even one that has no idea this project exists.

**Claude Code specific, doesn't transfer:**
- The hooks (`PreCompact`, `SessionStart`, `Stop`, `SessionEnd`, `UserPromptSubmit`) are Claude Code's own mechanism. Other tools have different, and sometimes no, equivalent. Without a hook, you lose the automatic parts: the pre-compaction safety net, the startup pull, and the background push. Everything still works by running the CLI and skills by hand.
- The `.claude/skills/` format is Claude Code's. The instructions inside each `SKILL.md` are plain enough to copy into another tool's equivalent (a Cursor rule, a Codex prompt file), but that's a manual port, not automatic.

If you wire this up with another agent, a PR describing what you did (and which hook, if any, you used in its place) is welcome. See `CONTRIBUTING.md`.

The per-repo `AGENTS.md` symlink needs Windows Developer Mode; without it, the repo gets a one-line `CLAUDE.md` import instead, which only Claude Code reads.

## Extending

- **Topic:** add `topics/<topic>.md` with `cap:` frontmatter, then a row in the router table in `CLAUDE.md`.
- **Skill:** add `.claude/skills/<name>/SKILL.md`, add `<name>` to `skills.txt`, and re-run the installer.
- **Repo:** add a line to `repos.txt` and re-run the installer.

## Updating your private copy from this template

```
git remote add template https://github.com/tomziebro/claude-brain.git   # once
git pull template main
```
Then re-run the installer.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `install.ps1 cannot be loaded ... not digitally signed` | Use `install.cmd`, or `powershell -ExecutionPolicy Bypass -File .\install.ps1` |
| `indexed 0 messages` | Normal on a machine where you haven't used Claude Code yet |
| Repo got `CLAUDE.md` but no `AGENTS.md` | Windows Developer Mode is off; Claude still works, other agents won't see it |
| `BRAIN: last sync failed` at session start | Run `python tools/brain.py sync` and read the error, usually a merge conflict. Resolve it with git, then sync again |
| Skills missing after updating from the template | Re-run the installer; skill links moved from `skills/` to `.claude/skills/` |
| Hooks not firing | `/hooks` in Claude Code lists them; check `.local/errors.log` |

## Safety

- The brain syncs to GitHub. Never put secrets, credentials, or sensitive work data in it, including checkpoints, which quote your messages.
- On a machine whose work must not leave it, set `"sync_push": false` in `.local/config.json`, or use a remote your employer approves.

### secret scan

three layers stop a token or password from reaching github.

1. **sync.** before sync commits, it scans the staged changes. before it pushes, it scans every commit going out. if it finds something, nothing is committed or pushed. the files stay on disk, and the next session start shows `BRAIN: last sync failed (secret scan blocked ...)` with the file and line.
2. **pre-commit hook.** the installer writes `.git/hooks/pre-commit` in the brain repo, so your own `git commit` gets the same scan. cloud sessions write it at session start. git doesn't version `.git/hooks`, so re-run the installer on each machine once.
3. **github actions.** `.github/workflows/secret-scan.yml` runs gitleaks on every push and pull request, over full history.

the scan uses [gitleaks](https://github.com/gitleaks/gitleaks) when it's on your PATH. without it, a basic built-in scan checks common token shapes (aws, github, anthropic, openai, slack, google, stripe, private keys, `password=...`). install gitleaks for the full rule set:

```
# windows: download gitleaks_<version>_windows_x64.zip from the releases page, put gitleaks.exe on your PATH
# macos
brew install gitleaks
# any os with go
go install github.com/zricethezav/gitleaks/v8@latest
```

check it with `python tools/brain.py scan`. a false alarm... add `gitleaks:allow` to that line. `"secret_scan": "gitleaks"` refuses to sync when gitleaks is missing. `"off"` turns the scan off.

if a secret was already pushed, deleting it isn't enough. rotate the token first.

### private and public copies

if you keep a private brain and publish a public template from it, a buffer keeps the two apart. nothing private should ever cross.

1. **a marker in each repo.** `BRAIN_ROLE` holds one word, `private` or `public`. a missing or unknown marker counts as public, so a mistake fails safe. in a public repo, sync, checkpoints, dedupe and the pre-compaction snapshot write nothing, and the writing skills (save-state, remember, checkpoint, consolidate) stop at their first step. `python tools/brain.py role` prints it.
2. **one way only.** you never edit the public repo by hand. in the private brain, run `python tools/brain.py export-public --to <your public clone>`. it copies only the tracked files in `public-allowlist.txt`, and never `BRAIN_ROLE`, `config.json`, `core/`, `projects/`, `checkpoints/` or `repos.txt`. it scans every file for private terms and secrets first, and copies nothing if it finds one. it leaves the changes staged in the public clone for you to read and commit. the public pre-commit hook takes only a commit that matches the last export. to commit there by hand once: `BRAIN_ALLOW_MANUAL=1 git commit ...`.
3. **a private terms tripwire.** a list of words that must never go public: your name, family, employer, companies, address, emails. it lives outside every repo, at `~/.config/brain/private-terms.txt` (`"private_terms"` in config, or `BRAIN_PRIVATE_TERMS`). `python tools/brain.py terms init` writes a starter file, `terms check` counts it. the public repo's pre-commit and pre-push hooks block any commit, file name or commit message that has one of the words, and block everything when the list is missing. matching is case-insensitive and whole-word, and a space also matches `-`, `_`, `.` or nothing. `skip: LICENSE` leaves a file out. the hooks print the file and line, never the word.
4. **a wrong-remote check.** `"public_repo"` in the private brain's config (e.g. `you/claude-brain`) makes sync and the pre-push hook refuse to push the private brain there.
5. **ci on the public repo.** the workflow also scans every file and every pushed commit for private terms when `BRAIN_ROLE` is public. add the list as a repository secret named `PRIVATE_TERMS` (settings, secrets and variables, actions), one term per line. without it the check fails. the log names the file and line only.

hooks can be skipped with `--no-verify`. ci is the backstop for that, so add the secret.

## Config

Defaults are in `config.json`. Override them per machine in `.local/config.json`.

| Key | Default | Meaning |
|---|---|---|
| `nudge_every` | 15 | prompts between checkpoint nudges (0 = off) |
| `checkpoint_keep` | 5 | checkpoints kept per project per kind |
| `inject_max_bytes` | 3000 | max checkpoint text injected after compaction or resume |
| `startup_inject` | `pointer` | `full` injects the checkpoint on every startup |
| `pull_on_start` | true | `git pull` the brain when a session starts |
| `sync_push` | false here, true in your copy | commit and push brain changes |
| `remote` / `branch` | `origin` / `main` | where sync pulls from and pushes to |
| `cap_warn` | 0.8 | fraction of a file's cap that triggers a consolidate nudge |
| `secret_scan` | `auto` | `auto`: gitleaks if installed, else basic scan. `gitleaks`: require gitleaks. `off`: no scan |
| `private_terms` | `~/.config/brain/private-terms.txt` | words the public repo blocks. keep it outside every repo |
| `public_repo` | empty | `owner/name` of your public copy. the private brain refuses to push there |

Uninstall the hooks with `python tools/brain.py uninstall`.

## Status

Tested end to end on Linux, including a simulated cloud session pushing from a `claude/` branch. Installed on Windows 11 with Python 3.11. Also tested from a real phone cloud session: it checkpointed and pushed to main as expected. Open an issue with what you find.
