# Checkpoint: website
- Worked on the contact form.
- Added spam protection.
- Fixed some issues with the worker.
- Next: finish styling.

<!--
Why this fails after compaction:
- No why: the next session may "improve" it by switching to reCAPTCHA, the option already rejected.
- No constraints: "no cookie banner" and "don't touch the header" are gone, which are exactly the nuances compaction drops.
- No identifiers: which files? Which service? Which secret?
- No gotchas: the wrangler --remote trap will be hit again.
Compare checkpoint-good.md.
-->
