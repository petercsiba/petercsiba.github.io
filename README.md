# petercsiba.github.io

Peter Csiba's personal site, published with [GitHub Pages](https://pages.github.com/) at [www.petercsiba.com](https://www.petercsiba.com).

The site is intentionally dependency-free: plain HTML, one stylesheet, local images, and downloadable documents. No framework, JavaScript, or build step is required to serve it.

## Preview locally

You can open `index.html` directly in a browser; stylesheet and image paths are relative, so the homepage renders without a server.

For normal navigation through the archive’s clean URLs, use a local server:

```sh
python3 -m http.server 8000
```

Then open <http://localhost:8000/>.

## Featured interview

The pinned `⭐ Featured` interview is generated from `scripts/featured-interview.txt` and rendered as a newspaper-style article at `/featured/its-a-people-problem-not-a-tech-problem/`. Its source text and episode links live in the generator configuration so it can be refreshed without editing generated HTML.

## Archived csip.sk content

The 2009–2017 blog, Projects, and Studies pages were recovered from Internet Archive. See [`scripts/README.md`](scripts/README.md) for the resumable migration utility and [`scripts/csip-migration-report.md`](scripts/csip-migration-report.md) for recovery details.

## Recent writing · 2023–2024 (Substack, dev.to &amp; Medium)

Nine articles were migrated into `2023/` and `2024/` following the same dependency-free HTML template as the archive. Each page keeps a link to the original source (top note, sidebar card, and footer) and uses locally hosted images:

### 2024 — dev.to &amp; Medium
- 2024-11-26 — [The Health Insurance Tax](2024/11/26/wtf-health-insurance-cost-in-usa/) — [Medium](https://medium.com/@petercsiba/wtf-health-insurance-cost-in-usa-6159d60f03eb)
- 2024-09-20 — [Coding with Speed of AI: If you build it, they will come](2024/09/20/coding-with-speed-of-ai-if-you-build-it-they-will-come/) — [dev.to](https://dev.to/petercsiba/coding-with-speed-of-ai-if-you-build-it-they-will-come-4jac)
- 2024-09-06 — [Fly.io registry for custom base Dockerfiles](2024/09/06/re-using-dockerfilebase-with-your-flyio-deployments/) — [dev.to](https://dev.to/petercsiba/re-using-dockerfilebase-with-your-flyio-deployments-20fj)
- 2024-08-23 — [Appealing Property Taxes in SF — a homeowners playbook.](2024/08/23/appealing-property-taxes-in-sf-a-homeowners-guide/) — [Medium](https://medium.com/@petercsiba/appealing-property-taxes-in-sf-a-homeowners-guide-51f56edc1e64)
- 2024-05-10 — [Hello!](2024/05/10/hello/) — [dev.to](https://dev.to/petercsiba/hello-l3l)

### 2023 — Substack (Unsupervised Journey)
- 2023-10-31 — [AI Sketch Artist: Can it really learn any style?](2023/10/31/ai-sketch-artist-can-it-really-learn/) — [Substack](https://blog.petercsiba.com/p/ai-sketch-artist-can-it-really-learn)
- 2023-09-25 — [How to overcome Writer's Block](2023/09/25/how-to-overcome-writers-block/) — [Substack](https://blog.petercsiba.com/p/how-to-overcome-writers-block)
- 2023-09-16 — [From birthday wish to hackathon: Speech to Excel](2023/09/16/from-birthday-wish-to-hackathon-speech/) — [Substack](https://blog.petercsiba.com/p/from-birthday-wish-to-hackathon-speech)
- 2023-09-14 — [Unsupervised Journey](2023/09/14/unsupervised-journey/) — [Substack](https://blog.petercsiba.com/p/unsupervised-journey)

Images: covers and body images were downloaded from dev.to S3, Medium (`miro.medium.com`), and Substack S3, resized to max 1200 px wide and re-encoded to WebP (quality 80) under `images/2023/` and `images/2024/` (30 images, ~1.5 MB total). No remote CDN images remain in the article bodies; all `<img src>` point to local files.
