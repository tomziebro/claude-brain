---
cap: 8192
description: Cross-cutting lessons and decisions (with the why). Always loaded. Consolidated when over 80% of cap.
---
# Memory
- 2026-12-03: Tooling scripts are stdlib-only Python (why: runs on locked-down machines with no package installs).
- 2026-12-03: On Windows, use directory junctions, not symlinks (why: symlinks need admin rights or Developer Mode).
- 2026-12-03: Downloaded .ps1 files are blocked; ship a .cmd wrapper with -ExecutionPolicy Bypass (why: first-run failure for every new user).
- 2026-12-03: Git repos use SHA-1 object format (why: SHA-256 repos can't push to or pull from SHA-1 remotes; tool support is thin).
- 2026-12-03: Never put credentials or sensitive work data in the brain (why: it syncs to GitHub).
