# Checkpoint: website: contact form spam fix
## Decisions
- Turnstile on the contact form (why: free, already on Cloudflare; rejected reCAPTCHA because of the Google cookie, rejected honeypot-only because bots got through last month).
- Validate the token in the Worker, not client-side (why: client checks are bypassable).
## Constraints (user's exact words)
- "no cookie banner, ever"
- "don't touch the header partial until after Friday's demo"
## State
- Done: Worker verifies token (`workers/contact/index.js`), widget added to `contact.html`.
- In progress: error message styling.
- Files: workers/contact/index.js, contact.html, assets/css/form.css
## Open threads
- Set `TURNSTILE_SECRET` in the Cloudflare dashboard (user will do it; don't commit it).
- Does the form need a fallback if Turnstile's script is blocked?
## Gotchas
- `wrangler dev` needs `--remote` for Turnstile to validate; the local test key always passes.
