#!/usr/bin/env node
// Re-sync Peter Csiba's LinkedIn posts (with comments) into posts.json.
// Usage: APIFY_TOKEN=... node sync.mjs [--posted-limit month]
// Token only from env — never commit it. See README.md.
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const ACTOR_ID = "A3cAPGpwBEG8RJwse"; // harvestapi/linkedin-profile-posts
const PROFILE = "https://www.linkedin.com/in/peter-csiba/";
const token = process.env.APIFY_TOKEN;
if (!token) { console.error("Set APIFY_TOKEN (console.apify.com/settings/integrations)"); process.exit(1); }

const postedLimit = process.argv.includes("--posted-limit")
  ? process.argv[process.argv.indexOf("--posted-limit") + 1] : "any";
const input = {
  targetUrls: [PROFILE], maxPosts: 0, postedLimit,
  includeQuotePosts: true, includeReposts: true,
  scrapeReactions: false, scrapeComments: true, maxComments: 1000,
  commentsPostedLimit: "any",
};
const api = (p) => `https://api.apify.com/v2/${p}?token=${token}`;

console.log("starting actor run (all posts + comments)...");
let run = await (await fetch(api(`acts/${ACTOR_ID}/runs`), {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
})).json().then(r => r.data);
while (!["SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"].includes(run.status)) {
  await new Promise(r => setTimeout(r, 5000));
  run = (await (await fetch(api(`actor-runs/${run.id}`))).json()).data;
  console.log(" status:", run.status);
}
if (run.status !== "SUCCEEDED") { console.error("run failed:", run.status); process.exit(1); }
const datasetId = run.defaultDatasetId;

let items = [];
for (let offset = 0; ; offset += 40) {
  const page = await (await fetch(api(`datasets/${datasetId}/items?clean=1&limit=40&offset=${offset}`))).json();
  items = items.concat(page);
  if (page.length < 40) break;
}

// Normalize (same shape as the initial MCP sync) and upsert by id.
const slimPost = (p) => ({
  kind: "post", id: p.id, url: p.linkedinUrl, date: p.postedAt?.date || p.createdAt || null,
  text: p.content || "", likes: p.engagement?.likes ?? null,
  commentsCount: p.engagement?.comments ?? null, shares: p.engagement?.shares ?? null,
  images: (p.postImages || []).map(x => typeof x === "string" ? x : (x.url || null)).filter(Boolean),
  videoUrl: p.postVideo?.videoUrl || null,
  repostOf: p.repost ? { author: p.repost.author?.name || null, username: p.repost.author?.publicIdentifier || null, url: p.repost.linkedinUrl || null, text: p.repost.content || null } : null,
  comments: [],
});
const slimComment = (c) => ({
  id: c.id, url: c.linkedinUrl || null, postId: c.postId || null, date: c.createdAt || null,
  text: c.commentary || "", likes: c.engagement?.likes ?? null,
  actor: c.actor ? { name: c.actor.name || null, url: c.actor.linkedinUrl || null, position: c.actor.position || null } : null,
});

const postsPath = join(HERE, "posts.json");
const doc = existsSync(postsPath) ? JSON.parse(readFileSync(postsPath, "utf8"))
  : { profile: PROFILE, actor: "harvestapi/linkedin-profile-posts", posts: [], orphanComments: [] };
const byId = new Map(doc.posts.map(p => [p.id, p]));
for (const it of items.filter(i => i.type === "post")) {
  const fresh = slimPost(it);
  const old = byId.get(fresh.id);
  byId.set(fresh.id, old ? { ...fresh, comments: old.comments } : fresh);
}
for (const it of items.filter(i => i.type === "comment")) {
  const c = slimComment(it);
  const parent = byId.get(c.postId);
  if (!parent) continue; // orphan comments are dropped, matching the initial sync (0 orphans)
  const i = parent.comments.findIndex(x => x.id === c.id);
  if (i >= 0) parent.comments[i] = c; else parent.comments.push(c);
}
doc.posts = [...byId.values()].sort((a, b) => String(b.date).localeCompare(String(a.date)));
for (const p of doc.posts) p.comments.sort((a, b) => String(a.date).localeCompare(String(b.date)));
doc.runId = run.id; doc.datasetId = datasetId; doc.syncedAt = new Date().toISOString();
doc.input = input;
doc.counts = { items: items.length, posts: doc.posts.length, comments: doc.posts.reduce((n, p) => n + p.comments.length, 0), orphanComments: 0 };
writeFileSync(postsPath, JSON.stringify(doc, null, 1) + "\n");

const manifestPath = join(HERE, "manifest.json");
const manifest = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, "utf8")) : {};
Object.assign(manifest, {
  lastRunId: run.id, lastDatasetId: datasetId, lastSyncedAt: doc.syncedAt, input,
  counts: { posts: doc.counts.posts, comments: doc.counts.comments,
    earliestPost: doc.posts.at(-1)?.date || null, latestPost: doc.posts[0]?.date || null },
});
writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + "\n");
console.log(`synced: ${doc.counts.posts} posts, ${doc.counts.comments} comments (run ${run.id})`);
console.log("now run: python3 data/linkedin/generate-md.py");
