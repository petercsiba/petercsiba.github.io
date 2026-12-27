# LinkedIn public-presence ledger

Long-term record of Peter Csiba's public LinkedIn posts, synced from Apify
Actor `harvestapi/linkedin-profile-posts` (maxPosts: 0 = all posts).
Purpose: personal page as a ledger of public online presence — re-sync
periodically so new posts/comments append here automatically.

## Files

- `posts.json` — normalized ledger: 29 posts (2017-11-01 → 2026-12-26 at
  first sync) with nested comments (123), newest first. This is the source
  of truth; merge by post/comment `id` on re-sync.
- `posts.md` — human-readable rendering (index table + full text + comments).
- `manifest.json` — last run/dataset IDs, input, counts, pricing.
- `generate-md.py` — rebuilds `posts.md` from `posts.json`:
  `python3 data/linkedin/generate-md.py`
- `sync.mjs` — standalone re-sync via the Apify REST API (see below).

## Re-sync

**Via chat (recommended, uses your existing Apify MCP OAuth):**
> "sync my LinkedIn posts to data/linkedin, include comments"

**Standalone script (needs your own token, locally only):**
```bash
export APIFY_TOKEN="..."   # https://console.apify.com/settings/integrations — never commit/paste in chat
node data/linkedin/sync.mjs
python3 data/linkedin/generate-md.py
```
`sync.mjs` runs the Actor (`maxPosts: 0`, comments on, reactions off),
pages the dataset, upserts by `id` into `posts.json`, and updates
`manifest.json`. Cost per full sync ≈ $0.30 at FREE-tier pricing

Long-form posts (>500 chars) are published as blog pages on the homepage
by `scripts/linkedin-to-blog.py` (repo root): it renders
`/YYYY/MM/DD/<slug>/` pages with locally hosted images and maintains the
homepage archive years. Re-run it after every sync:
`python3 scripts/linkedin-to-blog.py`
($0.002/post + $0.002/comment); reactions are intentionally off
(they'd dominate cost). For cheaper incremental syncs, set
`postedLimit: "month"` in the input — but then new comments on older
posts won't be captured until the next full sync.

## Coverage / limits

Public posts, reposts and quote posts visible without login, plus their
top-level comments (up to 1000/post). Not covered: drafts, private posts,
deleted posts, DMs/messages, and comments Peter left on other people's
posts — use LinkedIn's own data export for those when it works.
