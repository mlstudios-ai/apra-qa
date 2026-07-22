# Frontend — Next.js SPA (static export)

Built **last** — PLAN.md Step 14. Deliberately minimal.

## Design (CLAUDE.md §5, §21)

- **Next.js static export** (`output: 'export'`) → static files in S3, served via
  CloudFront. **Not SSR, not Amplify** — SSR buys nothing for an SPA talking to an API
  and reintroduces always-on compute.
- Talks to the agent over **same-origin `/api/*`**. No absolute API/CloudFront URL is
  ever baked into the build — this keeps forks portable (they get their own domain or
  the default `*.cloudfront.net` for free).
- Scope: **auto-login** (one click to a working chat), streaming chat, remaining-quota
  indicator, and a **visible disclaimer** (this explains what standards say; it is not
  advice).

## Structure (to be populated at Step 14)

```
app/         routes / pages
components/  UI
lib/         API client, session/auth
tests/
```

Out of scope (CLAUDE.md §21): conversation history UI, admin panels, per-user accounts.
