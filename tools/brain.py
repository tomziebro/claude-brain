#!/usr/bin/env python3
"""claude-brain CLI and Claude Code hooks. Python 3.8+, standard library only.

  brain.py install                 link skills/repos, add hooks, write global CLAUDE.md block
  brain.py index                   index new Claude Code transcript lines into SQLite FTS5
  brain.py search "terms" [-n 8] [--project P]
  brain.py context ID [-k 3]       messages around a search hit
  brain.py checkpoint new|show|list [--project P] [--kind manual|auto]
  brain.py projects | stats | dedupe FILE | prune | sync [--pull-only]
  brain.py scan [--range A..B]     secret scan of staged changes (or commits); exit 1 if found
  brain.py role                    print private or public (from BRAIN_ROLE; missing counts as public)
  brain.py terms init|check|where  the local private-terms list the public side blocks
  brain.py scan-private [--range R | --tree]   private-terms scan (public repo, CI)
  brain.py export-public --to DIR  copy public-allowlist.txt files into the public repo, scanned first
  brain.py githook                 (re)write the git pre-commit and pre-push hooks
  brain.py hook precompact|sessionstart|sessionend|userprompt   (called by Claude Code)
"""
import argparse
import datetime as dt
import fnmatch
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

BRAIN = Path(__file__).resolve().parent.parent
LOCAL = BRAIN / ".local"
HOST = re.sub(r"[^A-Za-z0-9-]+", "-", socket.gethostname()).strip("-").lower() or "host"
MARK_START, MARK_END = "<!-- brain:start -->", "<!-- brain:end -->"
PROJECT_MARK = "<!-- brain:project -->"
HOOK_MARK = "# brain:secret-scan"
ROLE_FILE = "BRAIN_ROLE"  # one word: private or public. missing or anything else counts as public.
# never exported to the public repo, whatever public-allowlist.txt says
EXPORT_NEVER = ["BRAIN_ROLE", "core/*", "projects/*", "checkpoints/*", "repos.txt", "repos.local.txt",
                ".local/*", "*private-terms*", "public-allowlist.txt", "config.json"]
DEFAULTS = {
    "transcripts_dir": "~/.claude/projects",
    "nudge_every": 15,
    "checkpoint_keep": 5,
    "checkpoint_max_bytes": 4000,
    "inject_max_bytes": 3000,
    "startup_inject": "pointer",
    "pull_on_start": True,
    "sync_push": True,
    "cap_warn": 0.8,
    "secret_scan": "auto",
    "private_terms": "~/.config/brain/private-terms.txt",  # local only, never in a repo
    "public_repo": "",  # e.g. you/claude-brain: the private brain refuses to push there
    "remote": "origin",
    "branch": "main",
}
REMOTE_SESSION = os.environ.get("CLAUDE_CODE_REMOTE") == "true"  # Claude Code cloud session (phone/web)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------- helpers
def cfg():
    c = dict(DEFAULTS)
    for p in (BRAIN / "config.json", LOCAL / "config.json"):
        if p.exists():
            try:
                c.update(json.loads(p.read_text(encoding="utf-8")))
            except Exception:
                pass
    return c


def expand(p):
    return Path(os.path.expandvars(os.path.expanduser(str(p).strip())))


def slug(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-").lower()


def norm(p):
    return os.path.normcase(os.path.abspath(str(p))).rstrip("\\/")


def log(name, msg):
    try:
        LOCAL.mkdir(exist_ok=True)
        with open(LOCAL / name, "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    except Exception:
        pass


def read_text(p):
    return Path(p).read_text(encoding="utf-8", errors="replace")


def py_cmd():
    """Command line other agents should use to call this CLI."""
    return f'"{Path(sys.executable).as_posix()}" "{Path(__file__).resolve().as_posix()}"'


# ---------------------------------------------------------------- repos / projects
def read_repos():
    repos = {}
    for fn in ("repos.txt", "repos.local.txt"):  # local file overrides per machine
        p = BRAIN / fn
        if not p.exists():
            continue
        for line in read_text(p).splitlines():
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = [x.strip() for x in line.split("|")]
            name = slug(parts[0])
            path = parts[1] if len(parts) > 1 and parts[1] else ""
            url = parts[2] if len(parts) > 2 else ""
            prev = repos.get(name, {})
            repos[name] = {"path": str(expand(path)) if path else prev.get("path", ""),
                           "url": url or prev.get("url", "")}
    return repos


def project_for(cwd=None):
    c = norm(cwd or os.getcwd())
    best, blen = None, -1
    for name, r in read_repos().items():
        if not r["path"]:
            continue
        rp = norm(r["path"])
        if (c == rp or c.startswith(rp + os.sep)) and len(rp) > blen:
            best, blen = name, len(rp)
    if best:
        return best
    b = norm(BRAIN)
    if c == b or c.startswith(b + os.sep):
        return "brain"
    return slug(os.path.basename(c)) or "default"


# ---------------------------------------------------------------- transcripts
NOISE = re.compile(r"<(system-reminder|local-command-stdout|local-command-caveat|command-message|"
                   r"command-args|command-name)>.*?</\1>", re.S)


def iter_records(path, start=0):
    """Yield (obj, end_offset) for each complete JSONL line from start."""
    with open(path, "rb") as f:
        f.seek(start)
        while True:
            line = f.readline()
            if not line or not line.endswith(b"\n"):
                break  # EOF or partial line still being written
            pos = f.tell()
            try:
                yield json.loads(line), pos
            except Exception:
                yield None, pos


def parse(obj):
    if not isinstance(obj, dict) or obj.get("type") not in ("user", "assistant") or obj.get("isMeta"):
        return None
    content = (obj.get("message") or {}).get("content")
    texts, tools = [], []
    if isinstance(content, str):
        texts.append(content)
    elif isinstance(content, list):
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text":
                texts.append(b.get("text") or "")
            elif b.get("type") == "tool_use":
                tools.append((b.get("name") or "", b.get("input") or {}))
    text = NOISE.sub("", "\n".join(texts)).strip()
    return {"role": obj["type"], "text": text, "tools": tools, "ts": obj.get("timestamp") or "",
            "session": obj.get("sessionId") or "", "cwd": obj.get("cwd") or ""}


# ---------------------------------------------------------------- index / search
def db():
    LOCAL.mkdir(exist_ok=True)
    con = sqlite3.connect(str(LOCAL / "brain.db"), timeout=10)
    con.execute("CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, off INTEGER)")
    try:
        con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS msgs USING fts5(text, role UNINDEXED, "
                    "session UNINDEXED, project UNINDEXED, ts UNINDEXED, tokenize='porter unicode61')")
        fts = True
    except sqlite3.OperationalError:  # sqlite built without FTS5: plain table + LIKE search
        con.execute("CREATE TABLE IF NOT EXISTS msgs(text, role, session, project, ts)")
        fts = False
    return con, fts


def index_file(con, path):
    path = str(path)
    row = con.execute("SELECT off FROM files WHERE path=?", (path,)).fetchone()
    off = row[0] if row else 0
    size = os.path.getsize(path)
    if size < off:
        off = 0
    if size == off:
        return 0
    n, last, projs = 0, off, {}
    for obj, pos in iter_records(path, off):
        last = pos
        r = parse(obj)
        if not r or not r["text"]:
            continue
        if r["cwd"] not in projs:
            projs[r["cwd"]] = project_for(r["cwd"]) if r["cwd"] else "unknown"
        con.execute("INSERT INTO msgs(text, role, session, project, ts) VALUES(?,?,?,?,?)",
                    (r["text"][:4000], r["role"], r["session"], projs[r["cwd"]], r["ts"]))
        n += 1
    con.execute("INSERT OR REPLACE INTO files(path, off) VALUES(?,?)", (path, last))
    con.commit()
    return n


def index_all():
    root = expand(cfg()["transcripts_dir"])
    con, _ = db()
    total = 0
    if root.exists():
        for p in root.rglob("*.jsonl"):
            try:
                total += index_file(con, p)
            except Exception as e:
                log("errors.log", f"index {p}: {e}")
    return total


def cmd_index(a):
    print(f"indexed {index_all()} new messages")


def cmd_search(a):
    con, fts = db()
    toks = re.findall(r"\w+", a.query)
    if not toks:
        return print("no search terms")
    rows = []
    for joiner in (" ", " OR "):  # AND first, then OR for recall
        params, where = [], ""
        if a.project:
            where, params = " AND project=?", [a.project]
        if fts:
            q = a.query if a.raw else joiner.join(f'"{t}"' for t in toks)
            sql = ("SELECT rowid, ts, project, role, snippet(msgs, 0, '>>', '<<', ' ... ', 24) FROM msgs "
                   f"WHERE msgs MATCH ?{where} ORDER BY bm25(msgs) LIMIT ?")
            rows = con.execute(sql, [q] + params + [a.n]).fetchall()
        else:
            op = " AND " if joiner == " " else " OR "
            like = op.join(["text LIKE ?"] * len(toks))
            sql = (f"SELECT rowid, ts, project, role, substr(text, 1, 200) FROM msgs WHERE ({like}){where} "
                   "ORDER BY rowid DESC LIMIT ?")
            rows = con.execute(sql, [f"%{t}%" for t in toks] + params + [a.n]).fetchall()
        if rows or a.raw:
            break
    print("sessions (this machine):" if rows else "sessions (this machine): no matches")
    for rid, ts, proj, role, snip in rows:
        print(f"#{rid} {ts[:16].replace('T', ' ')} [{proj}] {role}: {' '.join(snip.split())}")
    notes = search_notes(toks, a.project, a.n)
    print("notes (synced brain files):" if notes else "notes (synced brain files): no matches")
    for line in notes:
        print(line)


def search_notes(toks, project, limit):
    """Plain-text search of the synced markdown, so recall works on any machine or in the cloud."""
    toks = [t.lower() for t in toks]
    dirs = ["checkpoints", "projects", ".claude/rules", ".claude/skills", "topics", "core"]
    if project:
        dirs = [f"checkpoints/{slug(project)}", f"projects/{slug(project)}"]
    hits = []
    for d in dirs:
        for p in sorted((BRAIN / d).rglob("*.md"), reverse=True):  # newest checkpoints first
            if "_template" in p.parts:
                continue
            for i, line in enumerate(read_text(p).splitlines(), 1):
                low = line.lower()
                score = sum(t in low for t in toks)
                if score:
                    hits.append((score, f"{p.relative_to(BRAIN).as_posix()}:{i}: {clip(line, 200)}"))
    hits.sort(key=lambda h: -h[0])  # stable: keeps newest-first order within a score
    best = hits[0][0] if hits else 0
    return [h for s, h in hits if s == best][:limit]


def cmd_context(a):
    con, _ = db()
    r = con.execute("SELECT session FROM msgs WHERE rowid=?", (a.id,)).fetchone()
    if not r:
        return print("no such id")
    for rid, ts, role, text in con.execute(
            "SELECT rowid, ts, role, text FROM msgs WHERE session=? AND rowid BETWEEN ? AND ? ORDER BY rowid",
            (r[0], a.id - a.k, a.id + a.k)):
        mark = ">>" if rid == a.id else "  "
        print(f"{mark}#{rid} {ts[:16].replace('T', ' ')} {role}: {text[:a.chars]}\n")


# ---------------------------------------------------------------- checkpoints
def ckpt_dir(proj):
    d = BRAIN / "checkpoints" / slug(proj)
    d.mkdir(parents=True, exist_ok=True)
    return d


def ckpts(proj, kind=None):
    d = BRAIN / "checkpoints" / slug(proj)
    if not d.exists():
        return []
    return sorted(p for p in d.glob("*.md") if not kind or p.stem.endswith("-" + kind))


def new_ckpt_path(proj, kind):
    return ckpt_dir(proj) / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{HOST}-{kind}.md"


def prune(proj, keep):
    for kind in ("auto", "manual"):
        for p in ckpts(proj, kind)[:-keep]:
            p.unlink()


def clip(s, n):
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 3] + "..."


def build_auto(transcript, session, proj):
    users, files, todos, tasks, last_asst = [], [], None, {}, ""
    for obj, _ in iter_records(transcript):
        r = parse(obj)
        if not r or (session and r["session"] and r["session"] != session):
            continue
        if r["role"] == "user" and r["text"]:
            users.append((r["ts"][:16].replace("T", " "), r["text"]))
        if r["role"] != "assistant":
            continue
        if r["text"]:
            last_asst = r["text"]
        for name, inp in r["tools"]:
            fp = inp.get("file_path") or inp.get("notebook_path")
            if fp and name in ("Edit", "Write", "MultiEdit", "NotebookEdit") and fp not in files:
                files.append(fp)
            if name == "TodoWrite" and isinstance(inp.get("todos"), list):
                todos = [(t.get("status", ""), t.get("content", "")) for t in inp["todos"] if isinstance(t, dict)]
            if name == "TaskCreate":
                tasks[str(len(tasks) + 1)] = ["pending", inp.get("subject", "")]
            if name == "TaskUpdate" and str(inp.get("taskId")) in tasks and inp.get("status"):
                tasks[str(inp["taskId"])][0] = inp["status"]
    items = todos if todos is not None else [tuple(v) for v in tasks.values()]
    max_b = int(cfg()["checkpoint_max_bytes"])

    def render(us):
        out = [f"# Auto-checkpoint: {proj}: {dt.datetime.now():%Y-%m-%d %H:%M} ({HOST})",
               f"_Mechanical extract before compaction, session {session[:8]}. An agent /checkpoint is better; "
               "this is the safety net._", ""]
        if users:
            out += ["## First request (verbatim)", f"- [{users[0][0]}] {clip(users[0][1], 600)}", ""]
        if us:
            out += ["## Recent user messages (verbatim, newest last)"]
            out += [f"- [{ts}] {clip(t, 400)}" for ts, t in us] + [""]
        if items:
            out += ["## Tasks"] + [f"- [{s}] {clip(c, 160)}" for s, c in items] + [""]
        if files:
            out += ["## Files edited"] + [f"- {f}" for f in files[-25:]] + [""]
        if last_asst:
            out += ["## Last assistant message (tail)", "> " + clip(last_asst[-700:], 700), ""]
        return "\n".join(out)

    recent = users[1:][-10:]
    text = render(recent)
    while len(text.encode("utf-8")) > max_b and recent:
        recent = recent[1:]
        text = render(recent)
    return text[:max_b]


def cmd_checkpoint(a):
    proj = a.project or project_for()
    if a.action == "new" and role() == "public":
        print("BRAIN: " + PUBLIC_MSG)
        sys.exit(1)
    if a.action == "new":
        prune(proj, int(cfg()["checkpoint_keep"]))
        print(new_ckpt_path(proj, a.kind).as_posix())
    elif a.action == "list":
        for p in ckpts(proj):
            print(p.relative_to(BRAIN).as_posix(), f"{p.stat().st_size}B")
    elif a.action == "show":
        print(latest_ckpt_text(proj, 100000) or f"no checkpoints for {proj}")


def latest_ckpt_text(proj, budget):
    """Newest manual checkpoint first, then newest auto if it is newer, within budget bytes."""
    m, au = ckpts(proj, "manual"), ckpts(proj, "auto")
    picks = []
    if m:
        picks.append(m[-1])
    if au and (not m or au[-1].name > m[-1].name):
        picks.append(au[-1])
    out = []
    for p in picks:
        t = read_text(p)
        room = budget - sum(len(x.encode()) for x in out)
        if room <= 200:
            break
        out.append(f"[{p.relative_to(BRAIN).as_posix()}]\n" + (t if len(t.encode()) <= room else t[:room] + "\n...(truncated)"))
    return "\n\n".join(out)


def cmd_projects(a):
    names = set(read_repos())
    names |= {p.name for p in (BRAIN / "projects").glob("*") if p.is_dir() and p.name != "_template"}
    names |= {p.name for p in (BRAIN / "checkpoints").glob("*") if p.is_dir()}
    for n in sorted(names):
        c = ckpts(n)
        print(f"{n:24} last checkpoint: {c[-1].stem[:15] if c else '-'}")


# ---------------------------------------------------------------- caps / consolidation
def cap_of(p):
    m = re.search(r"^cap:\s*(\d+)", read_text(p)[:400], re.M)
    return int(m.group(1)) if m else 0


def brain_files():
    fs = list((BRAIN / "core").glob("*.md")) + list((BRAIN / "topics").glob("*.md"))
    fs += list((BRAIN / ".claude" / "rules").glob("*.md"))
    fs += [p for p in (BRAIN / ".claude" / "skills").glob("*/SKILL.md") if cap_of(p)]  # only capped topic skills
    fs += [p for p in (BRAIN / "projects").glob("*/AGENTS.md") if p.parent.name != "_template"]
    return sorted(fs)


def over_cap():
    warn = float(cfg()["cap_warn"])
    return [p for p in brain_files() if cap_of(p) and p.stat().st_size >= warn * cap_of(p)]


def cmd_stats(a):
    warn = float(cfg()["cap_warn"])
    # the router plus every file it imports with @path (what loads in every session)
    router = BRAIN / "CLAUDE.md"
    imports = [BRAIN / l[1:].strip() for l in read_text(router).splitlines() if l.startswith("@")]
    always = router.stat().st_size + sum(p.stat().st_size for p in imports if p.exists())
    print(f"always-loaded: {always} B (~{always // 4} tokens)")
    for p in brain_files():
        size, cap = p.stat().st_size, cap_of(p)
        pct = size / cap if cap else 0
        flag = "!!" if cap and pct >= warn else "  "
        print(f"{flag} {p.relative_to(BRAIN).as_posix():40} {size:6} / {cap or '-':>6}  {pct:4.0%}")
    try:
        con, fts = db()
        n = con.execute("SELECT count(*) FROM msgs").fetchone()[0]
        print(f"index: {n} messages ({'fts5' if fts else 'LIKE fallback'})")
    except Exception:
        pass


def cmd_dedupe(a):
    if role() == "public":
        print("BRAIN: " + PUBLIC_MSG)
        sys.exit(1)
    p = Path(a.file)
    if not p.is_absolute():
        p = BRAIN / p
    seen, out, dropped = set(), [], 0
    for line in read_text(p).splitlines():
        key = re.sub(r"^- \d{4}-\d{2}-\d{2}:\s*", "- ", " ".join(line.split()).lower())
        if line.lstrip().startswith("- ") and key in seen:
            dropped += 1
            continue
        seen.add(key)
        out.append(line)
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"removed {dropped} duplicate lines from {p.relative_to(BRAIN).as_posix()}")


def cmd_prune(a):
    for d in (BRAIN / "checkpoints").glob("*"):
        if d.is_dir():
            prune(d.name, int(cfg()["checkpoint_keep"]))
    print("pruned")


# ---------------------------------------------------------------- git sync
def git_at(root, *args, timeout=60):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True, text=True,
                          timeout=timeout, env=env)


def git(*args, timeout=60):
    return git_at(BRAIN, *args, timeout=timeout)


# ---------------------------------------------------------------- private / public
def role_raw(root=BRAIN):
    try:
        return (Path(root) / ROLE_FILE).read_text(encoding="utf-8").strip().lower()
    except OSError:
        return ""


def role(root=BRAIN):
    """private only when BRAIN_ROLE says so. anything else is treated as the public repo: fail closed."""
    return "private" if role_raw(root) == "private" else "public"


PUBLIC_MSG = ("this is the public brain repo (BRAIN_ROLE isn't 'private'), so nothing is saved here. "
              "save to the private brain, then run `brain.py export-public` there. "
              "your own copy of the template? put the word private in its BRAIN_ROLE file.")

TERMS_TEMPLATE = """# private terms: words that must never reach the public brain repo.
# local file, never commit it. one per line, case-insensitive, whole words. a space also matches - _ . or none.
# re:<regex> for a pattern. skip:<path glob> to leave a public file out (e.g. skip: LICENSE).
# examples (replace these):
# Jane Example
# Acme Widgets LLC
# re:\\b555-01\\d\\d\\b
"""


def terms_path():
    return Path(os.environ.get("BRAIN_PRIVATE_TERMS") or expand(cfg()["private_terms"]))


def load_terms():
    """(patterns, skip globs). raises when the list is missing or empty, so the public side fails closed."""
    p = terms_path()
    if not p.exists():
        raise RuntimeError(f"private terms list not found at {p}. run `brain.py terms init`, add your terms, retry.")
    pats, skips = [], []
    for line in read_text(p).splitlines():
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        if t.lower().startswith("skip:"):
            skips.append(t[5:].strip())
        elif t.lower().startswith("re:"):
            pats.append(re.compile(t[3:].strip(), re.I))
        else:
            # spaces also match -, _, . or nothing, so "jane doe" catches jane-doe.md and JaneDoe
            body = r"[\s_.\-]*".join(re.escape(w) for w in t.split())
            pats.append(re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", re.I))
    if not pats:
        raise RuntimeError(f"private terms list {p} has no terms yet. add your name, family, employer, "
                           "companies, address and emails.")
    return pats, skips


def term_hits(text, pats, label):
    """file:line (private term #n). never prints the term itself: ci logs on a public repo are public."""
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        for n, rx in enumerate(pats, 1):
            if rx.search(line):
                hits.append(f"{label}:{i} (private term #{n})")
                break
    return hits


def added_lines(diff):
    """(file, line number, text) for every added line in a -U0 diff."""
    f, ln = "?", 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            f = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            ln = int(m.group(1)) - 1 if m else 0
        elif line.startswith("+"):
            ln += 1
            yield f, ln, line[1:]


def private_scan(target="staged", root=BRAIN):
    """private-terms scan. target: 'staged', 'tree' (every tracked file) or a git range. returns (ok, msg)."""
    try:
        pats, skips = load_terms()
    except Exception as e:
        return False, str(e)
    skip = lambda f: any(fnmatch.fnmatch(f, g) for g in skips)
    hits = []
    if target == "tree":
        for f in git_at(root, "ls-files", "-z").stdout.split("\0"):
            if not f or skip(f):
                continue
            hits += term_hits(f, pats, f + " (file name)")
            try:
                hits += term_hits((Path(root) / f).read_text(encoding="utf-8", errors="ignore"), pats, f)
            except OSError:
                pass
    else:
        if target == "staged":
            diff = git_at(root, "diff", "--cached", "-U0", "--no-color").stdout
        else:
            diff = git_at(root, "log", "-p", "-U0", "--no-color", "--format=", *target.split()).stdout
            for n, msg in enumerate(git_at(root, "log", "--format=%B%x00", *target.split()).stdout.split("\0")):
                hits += term_hits(msg, pats, f"commit message {n + 1}")
        if target == "staged":
            names = git_at(root, "diff", "--cached", "--name-only", "--diff-filter=ACR", "-z").stdout
        else:
            names = git_at(root, "log", "--name-only", "--diff-filter=ACR", "--format=", "-z",
                           *target.split()).stdout
        for f in sorted(set(n.strip() for n in names.split("\0") if n.strip())):
            if skip(f):
                continue
            hits += term_hits(f, pats, f + " (file name)")
            if fnmatch.fnmatch(f.lower(), "*private-terms*"):
                hits.append(f"{f} (the private terms list itself)")
        for f, ln, text in added_lines(diff):
            if not skip(f):
                hits += [h.replace(":1 (", f":{ln} (", 1) for h in term_hits(text, pats, f)]
    if hits:
        return False, "private terms found: " + ", ".join(hits[:15])
    return True, "private terms: none found"


def stamp_path(root):
    d = git_at(root, "rev-parse", "--git-path", "brain-export-tree", timeout=10).stdout.strip()
    return Path(d) if os.path.isabs(d) else Path(root) / d


def export_stamp_ok(root=BRAIN):
    """the public repo only takes commits that match the last export-public. BRAIN_ALLOW_MANUAL=1 overrides once."""
    if os.environ.get("BRAIN_ALLOW_MANUAL") == "1":
        return True
    st = stamp_path(root)
    tree = git_at(root, "write-tree").stdout.strip()
    return st.exists() and tree and read_text(st).strip() == tree


def public_checks(target="staged"):
    """extra checks when this repo is the public one: private terms, and (on commit) export-only."""
    ok, msg = private_scan(target)
    if not ok:
        return False, msg
    if target == "staged" and not export_stamp_ok():
        return False, ("the public repo only takes changes from export-public. change the private brain and run "
                       "`brain.py export-public --to <this repo>` there. to commit by hand once: "
                       "BRAIN_ALLOW_MANUAL=1 git commit ...")
    return True, msg


def norm_repo(u):
    u = u.strip().lower().replace(":", "/").rstrip("/")
    return u[:-4] if u.endswith(".git") else u


# ---------------------------------------------------------------- secret scan
# used only when gitleaks isn't installed. high-confidence token shapes, so false alarms stay rare.
BASIC_RULES = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}")),
    ("slack-token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("stripe-key", re.compile(r"\b[rs]k_live_[0-9A-Za-z]{20,}")),
    ("password-assignment", re.compile(r"(?i)\b(?:password|passwd|pwd|secret|api[_-]?key|token)\b\s*[:=]\s*['\"]?[^\s'\"<>]{8,}")),
]


def _basic_scan(target):
    """Scan added lines of the staged diff (target 'staged') or of a commit range."""
    if target == "staged":
        out = git("diff", "--cached", "-U0", "--no-color", timeout=60).stdout
    else:
        out = git("log", "-p", "-U0", "--no-color", "--format=", *target.split(), timeout=60).stdout
    hits = []
    for f, ln, line in added_lines(out):
        if "gitleaks:allow" in line:
            continue
        for name, rx in BASIC_RULES:
            if rx.search(line):
                hits.append(f"{f}:{ln} ({name})")
                break
    return hits


def scan(target="staged"):
    """Secret scan before a commit or push. target: 'staged' or a git range like origin/main..HEAD.
    Returns (ok, message). Uses gitleaks when installed, else a basic built-in scan."""
    mode = str(cfg()["secret_scan"]).lower()
    if mode == "off":
        return True, "secret scan off"
    gl = shutil.which("gitleaks")
    if gl:
        args = [gl, "git", "--no-banner", "--redact", "--exit-code", "3",
                "--report-format", "json", "--report-path", "-"]
        args += ["--pre-commit", "--staged"] if target == "staged" else ["--log-opts", target]
        r = subprocess.run(args + [str(BRAIN)], capture_output=True, text=True, timeout=180)
        if r.returncode == 0:
            return True, "gitleaks: no leaks"
        if r.returncode != 3:
            return False, "gitleaks failed: " + (r.stderr or r.stdout).strip()[-300:]
        try:
            found = [f"{x.get('File')}:{x.get('StartLine')} ({x.get('RuleID')})" for x in json.loads(r.stdout)]
        except Exception:
            found = ["see `gitleaks git -v`"]
        return False, "gitleaks found: " + ", ".join(found[:10])
    if mode == "gitleaks":
        return False, "gitleaks is not installed and secret_scan is set to 'gitleaks'"
    hits = _basic_scan(target)
    if hits:
        return False, "basic scan found (gitleaks not installed): " + ", ".join(hits[:10])
    return True, "basic scan: nothing found (install gitleaks for a full scan)"


def cmd_scan(a):
    target = a.range or "staged"
    if role() == "public":
        ok, msg = public_checks(target)
        if not ok:
            print("BRAIN public repo check: " + msg)
            sys.exit(1)
    ok, msg = scan(target)
    print(msg if ok else "BRAIN secret scan: " + msg + "\nremove the secret, or add `gitleaks:allow` "
          "to the line if it's a false alarm.")
    sys.exit(0 if ok else 1)


def cmd_scan_private(a):
    ok, msg = private_scan("tree" if a.tree else (a.range or "staged"))
    print(msg)
    sys.exit(0 if ok else 1)


def cmd_prepush(a):
    """git pre-push hook. args: remote name, url. stdin: <local ref> <local sha> <remote ref> <remote sha>."""
    pub = cfg().get("public_repo") or ""
    if role() == "private" and pub and norm_repo(a.url or "").endswith("/" + norm_repo(pub)):
        print(f"BRAIN: refusing to push the private brain to the public repo {pub}. "
              "use `brain.py export-public` to send files there.")
        sys.exit(1)
    zero = "0" * 40
    for line in sys.stdin.read().splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[1].strip("0") == "":
            continue  # malformed, or a branch delete
        local, remote = parts[1], parts[3]
        rng = f"{remote}..{local}" if remote.strip("0") and remote != zero else f"{local} --not --remotes"
        for check in ((public_checks,) if role() == "public" else ()) + (scan,):
            ok, msg = check(rng)
            if not ok:
                print(f"BRAIN pre-push blocked {parts[0]}: {msg}")
                sys.exit(1)
    sys.exit(0)


def cmd_role(a):
    print(role())


def cmd_terms(a):
    p = terms_path()
    if a.action == "where":
        print(p)
    elif a.action == "init":
        if p.exists():
            print(f"{p} already exists")
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(TERMS_TEMPLATE, encoding="utf-8")
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass
        print(f"wrote {p}. add one term per line: your name, family, employer, companies, address, emails.")
    else:
        try:
            pats, skips = load_terms()
        except Exception as e:
            print(e)
            sys.exit(1)
        inside = git_at(p.parent, "rev-parse", "--show-toplevel", timeout=10)
        if inside.returncode == 0 and git_at(p.parent, "check-ignore", "-q", str(p)).returncode != 0:
            print(f"warning: {p} is inside the git repo {inside.stdout.strip()} and not ignored. move it out.")
        print(f"{p}: {len(pats)} terms, {len(skips)} skipped paths")


def cmd_export_public(a):
    """one-way copy: tracked files that match public-allowlist.txt go to the public repo, scanned first.
    leaves the changes staged there for you to review and commit. never commits or pushes."""
    die = lambda m: (print("BRAIN export-public: " + m), sys.exit(1))
    if role() != "private":
        die("run this from the private brain (its BRAIN_ROLE must say private).")
    dst = Path(expand(a.to)).resolve()
    if dst == BRAIN.resolve():
        die("the target is this repo.")
    if not (dst / ".git").exists():
        die(f"{dst} isn't a git repo.")
    if role_raw(dst) != "public":
        die(f"{dst}/BRAIN_ROLE doesn't say public, so it could be a private copy. refusing.")
    if git_at(dst, "status", "--porcelain").stdout.strip():
        die(f"{dst} has uncommitted changes. commit or stash them first.")
    try:
        pats, _ = load_terms()
    except Exception as e:
        die(str(e))
    al = BRAIN / "public-allowlist.txt"
    if not al.exists():
        die("public-allowlist.txt is missing.")
    allow = [l.strip() for l in read_text(al).splitlines() if l.strip() and not l.strip().startswith("#")]
    files = sorted(f for f in git("ls-files", "-z").stdout.split("\0")
                   if f and any(fnmatch.fnmatch(f, g) for g in allow)
                   and not any(fnmatch.fnmatch(f, x) for x in EXPORT_NEVER))
    hits = []
    for f in files:
        text = (BRAIN / f).read_text(encoding="utf-8", errors="ignore")
        hits += term_hits(f, pats, f + " (file name)") + term_hits(text, pats, f)
        for i, line in enumerate(text.splitlines(), 1):
            if "gitleaks:allow" not in line:
                hits += [f"{f}:{i} ({n})" for n, rx in BASIC_RULES if rx.search(line)][:1]
    if hits:
        die("nothing copied. found: " + ", ".join(hits[:15]))
    changed = []
    for f in files:
        src, out = BRAIN / f, dst / f
        if out.exists() and out.read_bytes() == src.read_bytes():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, out)
        changed.append(f)
    if not changed:
        print(f"{dst} already matches ({len(files)} files checked).")
        return
    git_at(dst, "add", "--", *changed)
    gl = shutil.which("gitleaks")
    if gl and str(cfg()["secret_scan"]).lower() != "off":
        r = subprocess.run([gl, "git", "--no-banner", "--redact", "--pre-commit", "--staged", str(dst)],
                           capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            git_at(dst, "reset", "-q", "--hard")
            git_at(dst, "clean", "-fdq")
            die("gitleaks flagged the export; the public repo was put back. run `gitleaks git --staged -v`.")
    st = stamp_path(dst)
    st.write_text(git_at(dst, "write-tree").stdout.strip() + "\n", encoding="utf-8")
    hk = dst / "tools" / "brain.py"
    if hk.exists():
        subprocess.run([sys.executable, str(hk), "githook"], capture_output=True, text=True)
    print(f"exported {len(changed)} of {len(files)} files to {dst}, staged:")
    for f in changed:
        print("  " + f)
    print(f"review with `git -C {dst} diff --cached`, then commit and push from there. "
          "removed files aren't deleted there; remove them by hand with BRAIN_ALLOW_MANUAL=1.")


def cmd_githook(a):
    print(install_git_hook())


def sync(pull_only=False):
    if not (BRAIN / ".git").exists():
        return "not a git repo; skipped"
    if role() == "public" and not pull_only:
        return "public repo: nothing saved or pushed. " + PUBLIC_MSG
    LOCAL.mkdir(exist_ok=True)
    lock, err = LOCAL / "sync.lock", LOCAL / "sync_error.txt"
    try:
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
    except FileExistsError:
        if time.time() - lock.stat().st_mtime < 180:
            return "another sync is running; skipped"
        lock.unlink()
        return sync(pull_only)
    try:
        if not pull_only:
            git("add", "-A")
            if git("diff", "--cached", "--quiet").returncode != 0:
                ok, msg = scan("staged")
                if not ok:
                    git("reset", "-q")  # unstage; files stay on disk for the user to fix
                    raise RuntimeError(f"secret scan blocked the commit, nothing committed or pushed. {msg}")
                ident = [] if git("config", "user.email").stdout.strip() else \
                    ["-c", "user.name=claude-brain", "-c", "user.email=claude-brain@localhost"]
                where = "cloud" if REMOTE_SESSION else HOST
                # --no-verify: the staged changes were just scanned, no need for the pre-commit hook to rerun it
                git(*ident, "commit", "-q", "--no-verify", "-m",
                    f"brain: sync from {where} {dt.datetime.now():%Y-%m-%d %H:%M}")
        c = cfg()
        remote, branch = c["remote"], c["branch"]
        pub = c.get("public_repo") or ""
        url = git("remote", "get-url", remote).stdout if remote in git("remote").stdout.split() else ""
        if pub and url and norm_repo(url).endswith("/" + norm_repo(pub)):
            raise RuntimeError(f"remote {remote} points at the public repo {pub}. refusing to pull or push.")
        if c["sync_push"] and remote in git("remote").stdout.split():
            # Explicit remote/branch so it also works from a cloud session sitting on a claude/... branch.
            p = git("pull", "-q", "--rebase", "--autostash", remote, branch, timeout=15 if pull_only else 60)
            if p.returncode != 0 and "couldn't find remote ref" not in (p.stderr or ""):
                git("rebase", "--abort")
                raise RuntimeError("pull failed: " + (p.stderr or p.stdout).strip()[:300])
            if not pull_only:
                # commits made outside sync (by hand, or by an agent with no hook) get scanned here too
                base = f"{remote}/{branch}"
                rng = f"{base}..HEAD" if git("rev-parse", "--verify", "-q", base).returncode == 0 else "HEAD"
                ok, msg = scan(rng)
                if not ok:
                    raise RuntimeError(f"secret scan blocked the push of {rng}. {msg}")
                q = git("push", "-q", remote, f"HEAD:refs/heads/{branch}")
                if q.returncode != 0:
                    raise RuntimeError("push failed: " + q.stderr.strip()[:300])
        if err.exists():
            err.unlink()
        return "synced"
    except Exception as e:
        err.write_text(f"{dt.datetime.now():%Y-%m-%d %H:%M} {e}\n", encoding="utf-8")
        return f"sync failed: {e}"
    finally:
        if lock.exists():
            lock.unlink()


def cmd_sync(a):
    print(sync(a.pull_only))


def spawn(*args):
    """Run this CLI in the background so hooks return fast."""
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    try:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve())] + list(args), **kw)
    except Exception as e:
        log("errors.log", f"spawn {args}: {e}")


# ---------------------------------------------------------------- hooks
COMPACT_RULES = """BRAIN COMPACTION INSTRUCTIONS. In the summary, preserve:
- Every constraint, preference or correction the user gave, in their own words.
- Every decision and WHY; alternatives rejected and why.
- Exact identifiers: file paths, names, commands, versions, numbers, URLs, IDs.
- What failed and why, so it is not retried.
- Open threads, pending questions, and the immediate next step.
- Under a heading "To save", every lesson worth keeping past this session, so /save-state can file it after compaction.
Drop: raw tool output, file contents, dead-end exploration (keep only its conclusion)."""


def hook_precompact(inp):
    proj = project_for(inp.get("cwd"))
    tp, sid = inp.get("transcript_path"), inp.get("session_id") or ""
    lines = [COMPACT_RULES]
    if role() == "public":
        lines.append("BRAIN: " + PUBLIC_MSG + " No safety-net checkpoint was written.")
        tp = None
    if tp and os.path.exists(tp):
        try:
            con, _ = db()
            index_file(con, tp)
        except Exception as e:
            log("errors.log", f"precompact index: {e}")
        path = new_ckpt_path(proj, "auto")
        path.write_text(build_auto(tp, sid, proj), encoding="utf-8")
        prune(proj, int(cfg()["checkpoint_keep"]))
        lines.append(f"A safety-net checkpoint was saved to {path.relative_to(BRAIN).as_posix()} in the brain repo.")
    man = ckpts(proj, "manual")
    if man:
        lines.append(f"Latest agent checkpoint: {man[-1].relative_to(BRAIN).as_posix()}.")
    print("\n".join(lines))
    spawn("sync")


def hook_sessionstart(inp):
    c = cfg()
    src = inp.get("source") or "startup"
    proj = project_for(inp.get("cwd"))
    if REMOTE_SESSION:
        install_git_hook()  # .git/hooks isn't versioned, so a fresh cloud clone needs it each time
    if src == "startup" and c["pull_on_start"]:
        sync(pull_only=True)  # foreground so the checkpoint below is current (git timeout bounded)
    out = []
    err = LOCAL / "sync_error.txt"
    if err.exists():
        out.append(f"BRAIN: last sync failed ({read_text(err).strip()[:200]}). Tell the user; fix with `brain.py sync`.")
    if role() == "public":
        out.append("BRAIN: " + PUBLIC_MSG)
    elif src == "compact":
        # a hook can't run a skill itself, so ask for it as the first thing after compaction
        out.append("BRAIN: compaction just happened. Before anything else, run /save-state: file the summary's "
                   "\"To save\" items in the project's AGENTS.md or the topic files.")
    if src in ("compact", "resume") or (src == "startup" and c["startup_inject"] == "full"):
        t = latest_ckpt_text(proj, int(c["inject_max_bytes"]))
        if t:
            out.append(f"BRAIN checkpoint for project '{proj}' (restore nuance lost to compaction/restart):\n{t}")
    elif src == "startup":
        cs = ckpts(proj)
        if cs:
            out.append(f"BRAIN: project '{proj}' has a checkpoint from {cs[-1].stem[:13]}. "
                       f"If resuming work, run /load-project {proj}.")
    big = over_cap()
    if big:
        out.append("BRAIN: over 80% of cap: " + ", ".join(p.relative_to(BRAIN).as_posix() for p in big)
                   + ". Run /consolidate when convenient.")
    if out:
        print("\n\n".join(out))
    if src == "startup":
        spawn("index")


def hook_sessionend(inp):
    tp = inp.get("transcript_path")
    if tp and os.path.exists(tp):
        try:
            con, _ = db()
            index_file(con, tp)
        except Exception as e:
            log("errors.log", f"sessionend index: {e}")
    spawn("sync")


def hook_userprompt(inp):
    n = int(cfg()["nudge_every"])
    if n <= 0:
        return
    sf = LOCAL / "state.json"
    try:
        st = json.loads(read_text(sf)) if sf.exists() else {}
    except Exception:
        st = {}
    sid = inp.get("session_id") or "x"
    st = {sid: st.get(sid, 0) + 1}  # keep only the current session
    LOCAL.mkdir(exist_ok=True)
    sf.write_text(json.dumps(st), encoding="utf-8")
    if st[sid] % n == 0:
        print("BRAIN nudge: if anything important was decided or learned since the last /save-state or checkpoint, "
              "run /checkpoint (and /remember for durable facts) before continuing. If nothing, ignore this.")


def hook_stop(inp):
    """End of each turn: push brain edits right away (cheap no-op when nothing changed)."""
    if (BRAIN / ".git").exists() and git("status", "--porcelain", timeout=10).stdout.strip():
        spawn("sync")


HOOKS = {"precompact": hook_precompact, "sessionstart": hook_sessionstart, "sessionend": hook_sessionend,
         "userprompt": hook_userprompt, "stop": hook_stop}


def cmd_hook(a):
    try:
        raw = sys.stdin.buffer.read().decode("utf-8", "replace")
        inp = json.loads(raw) if raw.strip() else {}
    except Exception:
        inp = {}
    try:
        HOOKS[a.event](inp)
    except Exception as e:
        log("errors.log", f"hook {a.event}: {type(e).__name__}: {e}")
    sys.exit(0)  # never block Claude Code


# ---------------------------------------------------------------- install
def is_link(p):
    p = str(p)
    if os.path.islink(p) or (hasattr(os.path, "isjunction") and os.path.isjunction(p)):
        return True
    try:
        os.readlink(p)
        return True
    except (OSError, ValueError, AttributeError):
        return False


def remove_link(p):
    try:
        os.unlink(p)
    except OSError:
        os.rmdir(p)  # Windows directory symlink / junction


def link_dir(src, dst):
    """Directory symlink; on Windows fall back to a junction (no admin needed)."""
    try:
        os.symlink(str(src), str(dst), target_is_directory=True)
        return "symlink"
    except OSError:
        if os.name != "nt":
            raise
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(src)], capture_output=True, text=True)
        if r.returncode != 0:
            raise OSError(r.stdout + r.stderr)
        return "junction"


def write_block(path, block, marker_start=MARK_START, marker_end=MARK_END):
    """Insert or replace our marked block, preserving the user's own content."""
    old = read_text(path) if path.exists() else ""
    new_block = f"{marker_start}\n{block.strip()}\n{marker_end}\n"
    if marker_start in old and marker_end in old:
        pre, rest = old.split(marker_start, 1)
        post = rest.split(marker_end, 1)[1].lstrip("\n")
        text = pre + new_block + post
    else:
        text = new_block + ("\n" + old if old.strip() else "")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def install_git_hook(remove=False):
    """pre-commit and pre-push hooks in the brain repo: secret scan, plus the private-terms and export-only
    checks when BRAIN_ROLE is public. Leaves a hook it didn't write alone."""
    if not (BRAIN / ".git").exists():
        return "not a git repo; skipped"
    d = git("rev-parse", "--git-path", "hooks", timeout=10).stdout.strip() or ".git/hooks"
    hdir = BRAIN / d if not os.path.isabs(d) else Path(d)
    cmd = f'"{Path(sys.executable).as_posix()}" "{Path(__file__).resolve().as_posix()}"'
    done = []
    for name, run in (("pre-commit", f"exec {cmd} scan"), ("pre-push", f'exec {cmd} prepush "$1" "$2"')):
        hook = hdir / name
        ours = hook.exists() and HOOK_MARK in read_text(hook)
        if remove:
            if ours:
                hook.unlink()
            done.append(f"{name} " + ("removed" if ours else "not ours; left alone"))
            continue
        if hook.exists() and not ours:
            done.append(f"{name} already exists and isn't ours; left alone")
            continue
        hook.parent.mkdir(parents=True, exist_ok=True)
        hook.write_text(f"#!/bin/sh\n{HOOK_MARK} (written by brain.py install; delete to turn off)\n{run}\n",
                        encoding="utf-8", newline="\n")
        os.chmod(hook, 0o755)
        done.append(f"{name} hook installed")
    return ", ".join(done) + f" ({role()} repo)"


def install_hooks(settings, remove=False):
    data = {}
    if settings.exists() and read_text(settings).strip():
        data = json.loads(read_text(settings))
        bak = settings.with_name(settings.name + ".bak-brain")
        if not bak.exists():
            bak.write_text(read_text(settings), encoding="utf-8")
    hooks = data.setdefault("hooks", {})
    for ev in list(hooks):
        groups = []
        for g in hooks[ev] or []:
            g["hooks"] = [h for h in g.get("hooks", []) if "brain.py" not in json.dumps(h)]
            if g["hooks"]:
                groups.append(g)
        if groups:
            hooks[ev] = groups
        else:
            del hooks[ev]
    if not remove:
        me = str(Path(__file__).resolve())

        def h(ev, timeout):
            return [{"hooks": [{"type": "command", "command": sys.executable, "args": [me, "hook", ev],
                                "timeout": timeout}]}]
        for ev, name, t in (("PreCompact", "precompact", 60), ("SessionStart", "sessionstart", 30),
                            ("SessionEnd", "sessionend", 15), ("UserPromptSubmit", "userprompt", 5),
                            ("Stop", "stop", 15)):
            hooks.setdefault(ev, []).extend(h(name, t))
    if not hooks:
        del data["hooks"]
    if not remove:
        # read CLAUDE.md and AGENTS.md together, so a repo with its own CLAUDE.md still gets its project brain.
        # old plugin id on purpose: Claude Code before v2.1.285 reads only this one, later versions read either.
        pc = data.setdefault("pluginConfigs", {})
        if not any(k in pc for k in ("agents-md@builtin", "cc-plugin-agents-md@builtin")):
            pc["agents-md@builtin"] = {"options": {"instructionFiles": "claude-md-and-agents-md"}}
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def cmd_install(a):
    home = expand("~/.claude")
    say = lambda m: print("  " + m)
    print(f"brain: {BRAIN}")

    # 1. search index support
    con, fts = db()
    say("sqlite fts5: " + ("ok" if fts else "missing, using slower LIKE search"))

    if role() == "public":
        say("NOTE: " + PUBLIC_MSG)

    # 1b. secret scan: git pre-commit hook in the brain repo (sync scans on its own too)
    say("secret scan: " + install_git_hook())
    say("gitleaks: " + (shutil.which("gitleaks") or
                        "not found, using the basic built-in scan. install gitleaks for a full scan (see README)"))

    # 2. global CLAUDE.md block (user's own content is preserved)
    cli = py_cmd()
    write_block(home / "CLAUDE.md",
                f"@{(BRAIN / 'CLAUDE.md').as_posix()}\n"
                f"Brain repo: {BRAIN.as_posix()}\n"
                f"Brain CLI (<brain-cli> in skills): {cli}")
    say("global CLAUDE.md: brain block written")

    # 3. skills
    sk = home / "skills"
    sk.mkdir(parents=True, exist_ok=True)
    for name in [l.strip() for l in read_text(BRAIN / "skills.txt").splitlines()]:
        if not name or name.startswith("#"):
            continue
        src, dst = BRAIN / ".claude" / "skills" / name, sk / name
        if not src.exists():
            say(f"skill {name}: missing in .claude/skills, skipped")
            continue
        if dst.exists() or is_link(dst):
            if not is_link(dst):
                say(f"skill {name}: a real folder already exists at {dst}, skipped")
                continue
            remove_link(dst)
        say(f"skill {name}: {link_dir(src, dst)}")

    # 3b. rules: one link, so every rule in .claude/rules loads in every project
    rules_src, rules_dst = BRAIN / ".claude" / "rules", home / "rules" / "brain"
    if rules_src.exists():
        rules_dst.parent.mkdir(parents=True, exist_ok=True)
        if is_link(rules_dst):
            remove_link(rules_dst)
        if rules_dst.exists():
            say(f"rules: a real folder already exists at {rules_dst}, skipped")
        else:
            say(f"rules: {link_dir(rules_src, rules_dst)} at {rules_dst}")

    # 4. repos
    tmpl = read_text(BRAIN / "projects" / "_template" / "AGENTS.md")
    for name, r in read_repos().items():
        path = Path(r["path"]) if r["path"] else None
        pb = BRAIN / "projects" / name / "AGENTS.md"
        if not pb.exists():
            pb.parent.mkdir(parents=True, exist_ok=True)
            pb.write_text(tmpl.replace("{{name}}", name), encoding="utf-8")
        if not path:
            say(f"repo {name}: no path on this machine (set it in repos.local.txt)")
            continue
        if not path.exists() and r["url"]:
            c = subprocess.run(["git", "clone", r["url"], str(path)], capture_output=True, text=True)
            say(f"repo {name}: " + ("cloned" if c.returncode == 0 else "clone failed: " + c.stderr.strip()[:200]))
        if not path.exists():
            say(f"repo {name}: {path} not found, skipped")
            continue
        made = []
        ag = path / "AGENTS.md"
        if is_link(ag):
            remove_link(ag)
        if not ag.exists():
            try:
                os.symlink(str(pb), str(ag))
                made.append("AGENTS.md")
            except OSError:
                pass  # Windows without Developer Mode: CLAUDE.md import below still works for Claude
        cm = path / "CLAUDE.md"
        cl = path / "CLAUDE.local.md"
        if not cm.exists() or PROJECT_MARK in read_text(cm):
            cm.write_text(f"{PROJECT_MARK}\n@{pb.as_posix()}\n", encoding="utf-8")
            made.append("CLAUDE.md")
        elif is_link(ag):
            say(f"repo {name}: has its own CLAUDE.md; the AGENTS.md link loads alongside it")
        elif not cl.exists() or PROJECT_MARK in read_text(cl):
            # no AGENTS.md link here (the repo has its own, or no symlinks on windows): import from the local file
            cl.write_text(f"{PROJECT_MARK}\n@{pb.as_posix()}\n", encoding="utf-8")
            made.append("CLAUDE.local.md")
        else:
            say(f"repo {name}: has its own CLAUDE.md and CLAUDE.local.md; use /load-project {name} there")
        ex = path / ".git" / "info" / "exclude"
        if ex.parent.exists() and made:
            cur = read_text(ex) if ex.exists() else ""
            add = [m for m in made if m not in cur.split()]
            if add:
                with open(ex, "a", encoding="utf-8") as f:
                    f.write(("" if cur.endswith("\n") or not cur else "\n") + "\n".join(add) + "\n")
        say(f"repo {name}: linked {', '.join(made) or 'nothing new'} (git-excluded)")

    # 5. hooks
    install_hooks(home / "settings.json")
    say("hooks: PreCompact, SessionStart, SessionEnd, UserPromptSubmit, Stop added to ~/.claude/settings.json")
    say("project instructions: CLAUDE.md and AGENTS.md load together (unless you already set it)")

    # 6. env var for humans and other tools
    if os.name == "nt":
        subprocess.run(["setx", "BRAIN_HOME", str(BRAIN)], capture_output=True)
        say("BRAIN_HOME set (new terminals)")

    # 7. initial index
    say(f"indexed {index_all()} messages from existing transcripts")
    print("done. Restart Claude Code.")


def cmd_uninstall(a):
    install_hooks(expand("~/.claude/settings.json"), remove=True)
    install_git_hook(remove=True)
    print("hooks removed. Skills links and CLAUDE.md block left in place (delete manually if wanted).")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="claude-brain")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("install").set_defaults(f=cmd_install)
    sp.add_parser("uninstall").set_defaults(f=cmd_uninstall)
    sp.add_parser("index").set_defaults(f=cmd_index)
    s = sp.add_parser("search")
    s.add_argument("query")
    s.add_argument("-n", type=int, default=8)
    s.add_argument("--project")
    s.add_argument("--raw", action="store_true", help="pass query to FTS5 as-is")
    s.set_defaults(f=cmd_search)
    s = sp.add_parser("context")
    s.add_argument("id", type=int)
    s.add_argument("-k", type=int, default=3)
    s.add_argument("--chars", type=int, default=800)
    s.set_defaults(f=cmd_context)
    s = sp.add_parser("checkpoint")
    s.add_argument("action", choices=["new", "show", "list"])
    s.add_argument("--project")
    s.add_argument("--kind", default="manual", choices=["manual", "auto"])
    s.set_defaults(f=cmd_checkpoint)
    sp.add_parser("projects").set_defaults(f=cmd_projects)
    sp.add_parser("stats").set_defaults(f=cmd_stats)
    s = sp.add_parser("dedupe")
    s.add_argument("file")
    s.set_defaults(f=cmd_dedupe)
    sp.add_parser("prune").set_defaults(f=cmd_prune)
    s = sp.add_parser("scan")
    s.add_argument("--range", help="git range to scan, e.g. origin/main..HEAD (default: staged changes)")
    s.set_defaults(f=cmd_scan)
    s = sp.add_parser("scan-private")
    s.add_argument("--range", help="git range (default: staged changes)")
    s.add_argument("--tree", action="store_true", help="every tracked file as it is now")
    s.set_defaults(f=cmd_scan_private)
    s = sp.add_parser("prepush")
    s.add_argument("remote", nargs="?")
    s.add_argument("url", nargs="?")
    s.set_defaults(f=cmd_prepush)
    sp.add_parser("role").set_defaults(f=cmd_role)
    s = sp.add_parser("terms")
    s.add_argument("action", choices=["init", "check", "where"])
    s.set_defaults(f=cmd_terms)
    s = sp.add_parser("export-public")
    s.add_argument("--to", required=True, help="path to your clone of the public repo")
    s.set_defaults(f=cmd_export_public)
    sp.add_parser("githook").set_defaults(f=cmd_githook)
    s = sp.add_parser("sync")
    s.add_argument("--pull-only", action="store_true")
    s.set_defaults(f=cmd_sync)
    s = sp.add_parser("hook")
    s.add_argument("event", choices=list(HOOKS))
    s.set_defaults(f=cmd_hook)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
