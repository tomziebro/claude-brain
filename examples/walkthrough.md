# A day with the brain

Output below is from a real test run, with paths shortened.

## 1. Install (once per machine)

```
> install.cmd
python: C:\Users\you\AppData\Local\Programs\Python\Python311\python.exe
brain: C:\Users\you\repos\claude-brain
  sqlite fts5: ok
  global CLAUDE.md: brain block written
  skill checkpoint: junction
  ...
  repo website: linked AGENTS.md, CLAUDE.md (git-excluded)
  hooks: PreCompact, SessionStart, SessionEnd, UserPromptSubmit, Stop added to ~/.claude/settings.json
  indexed 1843 messages from existing transcripts
done. Restart Claude Code.
```

## 2. Start a session in a tracked repo

The brain pulls from git, and the repo's `AGENTS.md` loads automatically. If you left a checkpoint, you get one line, not the whole thing:

```
BRAIN: project 'website' has a checkpoint from 20261203-2359. If resuming work, run /load-project website.
```

## 3. Work. Decide something important. Checkpoint it.

You: *"Use Turnstile, not reCAPTCHA. No cookie banner, ever."*

Run `/checkpoint`. Claude writes something like [checkpoint-good.md](checkpoint-good.md), keeping the why and your exact words. The Stop hook pushes it to GitHub at the end of the turn.

Every 15 prompts, Claude gets a one-line reminder to checkpoint if anything important changed.

## 4. Context fills up, and compaction runs

The PreCompact hook saves a safety-net checkpoint and tells the summarizer what to keep:

```
BRAIN COMPACTION INSTRUCTIONS. In the summary, preserve:
- Every constraint, preference or correction the user gave, in their own words.
- Every decision and WHY; alternatives rejected and why.
- Exact identifiers: file paths, names, commands, versions, numbers, URLs, IDs.
...
A safety-net checkpoint was saved to checkpoints/website/20261203-235922-host-auto.md in the brain repo.
```

Right after compaction, SessionStart puts your checkpoint back:

```
BRAIN checkpoint for project 'website' (restore nuance lost to compaction/restart):
[checkpoints/website/20261203-235925-host-manual.md]
# Checkpoint: website: contact form spam fix
## Decisions
- Turnstile on the contact form (why: ...
```

## 5. A week later: "what did we decide about the spam fix?"

`/recall turnstile recaptcha` searches every past session on this machine, plus the synced notes:

```
sessions (this machine):
#4 2026-12-01 10:06 [website] assistant: Noted: >>Turnstile<< chosen, >>reCAPTCHA<< rejected (cookie banner).
#3 2026-12-01 10:05 [website] user: Use >>Turnstile<<, not >>reCAPTCHA<<. No cookie banner, ever.
notes (synced brain files):
checkpoints/website/20261203-235925-host-manual.md:3: - Turnstile on the contact form (why: free, already on Cloudflare; rejected reCAPTCHA ...
```

`brain.py context 3 -k 2` shows the messages around a hit.

## 6. Switch to your phone

Either:
- **Remote Control:** keep driving the same desktop session from the Claude app, with everything above working unchanged; or
- **Cloud session on your brain repo:** the Code tab in the Claude app. The router, core, skills, and hooks come from the repo, and `/load-project website` brings back the checkpoint. A `/checkpoint` written there is pushed to `main`, and your PC pulls it at the next session start.

## 7. Housekeeping

```
> python tools/brain.py stats
always-loaded: 1894 B (~473 tokens)
   core/memory.md                              349 /   8192    4%
   core/user.md                                321 /   4096    8%
!! topics/git.md                              5836 /   6144   95%
index: 1843 messages (fts5)
```

`!!` means a file is near its cap. `/consolidate` merges and trims it.
