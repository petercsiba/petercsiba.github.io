#!/usr/bin/env python3
"""Regenerate posts.md (human-readable ledger) from posts.json in this folder."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(HERE, "posts.json")
dst = os.path.join(HERE, "posts.md")

with open(src, encoding="utf-8") as f:
    d = json.load(f)

posts = d.get("posts", [])
out = []
out.append("# Peter Csiba — LinkedIn posts ledger\n")
out.append(f"- Profile: {d.get('profile','')}")
out.append(f"- Actor: `{d.get('actor','')}` · run `{d.get('runId','')}` · dataset `{d.get('datasetId','')}`")
out.append(f"- Synced: {d.get('syncedAt','')} · Posts: {len(posts)} · Comments: {sum(len(p.get('comments',[])) for p in posts)}\n")
out.append("## Index\n")
out.append("| Date | Post | Likes | Comments | Shares |")
out.append("|---|---|---|---|---|")
for p in posts:
    snippet = (p.get("text") or "").replace("\n", " ")[:90].replace("|", "\\|")
    out.append(f"| {(p.get('date') or '')[:10]} | [{snippet}…]({p.get('url','')}) | {p.get('likes')} | {p.get('commentsCount')} | {p.get('shares')} |")
out.append("\n## Posts (newest first)\n")

for p in posts:
    out.append(f"### {(p.get('date') or '')[:10]} — [{p.get('url','')}]({p.get('url','')})")
    out.append(f"*{p.get('likes')} likes · {p.get('commentsCount')} comments · {p.get('shares')} shares*\n")
    out.append(p.get("text") or "")
    if p.get("repostOf"):
        r = p["repostOf"]
        out.append(f"\n> **Repost of {r.get('author') or 'unknown'}:** {(r.get('text') or '')[:600]}")
        if r.get("url"):
            out.append(f"> Original: {r['url']}")
    for img in p.get("images") or []:
        out.append(f"\n![image]({img})")
    if p.get("videoUrl"):
        out.append(f"\nVideo: {p['videoUrl']}")
    comments = p.get("comments") or []
    if comments:
        out.append(f"\n#### Comments ({len(comments)})\n")
        for c in comments:
            who = (c.get("actor") or {}).get("name") or "Unknown"
            url = (c.get("actor") or {}).get("url") or ""
            link = f"[{who}]({url})" if url else who
            out.append(f"- **{link}** ({(c.get('date') or '')[:10]}, {c.get('likes') or 0} likes): {c.get('text','')}")
    out.append("\n---\n")

with open(dst, "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print(f"wrote {dst}: {len(posts)} posts")
