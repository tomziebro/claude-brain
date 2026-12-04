---
cap: 8192
description: Project brain for website. Loaded when working in this repo.
---
# website

## What this is
Marketing site for a small consulting company. Static HTML/CSS, no framework. Hosted on Cloudflare Pages from `main`.

## Build / test / deploy
- No build step. Preview: `npx serve .`
- Deploy: push to `main`; Cloudflare Pages builds automatically. Preview URLs for other branches.
- Check links before pushing: `npx linkinator . --recurse`

## Conventions and gotchas
- All pages share `partials/header.html`; edit there, not per page.
- Images go in `assets/img/` as WebP, max 200 KB.
- The contact form posts to a Cloudflare Worker (`workers/contact/`); it needs `TURNSTILE_SECRET` set in the dashboard, not in the repo.

## Decisions (with why)
- 2026-11-20: Cloudflare Pages over Netlify (why: DNS already on Cloudflare; one dashboard).
- 2026-11-21: No analytics cookies (why: no cookie banner needed).

## Open threads
- Capabilities page needs a past-performance section.
