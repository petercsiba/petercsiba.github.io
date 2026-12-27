# csip.sk archive migration

The public site is ordinary HTML, CSS, images, and documents. GitHub Pages does not need Python or any build step.

`migrate_csip.py` is the one-off, resumable migration utility used to recover the 2009–2017 WordPress site from Internet Archive. It:

- follows individual posts and their previous-post navigation;
- falls back to legacy `?p=<id>` captures and monthly archives when a pretty permalink was not captured;
- preserves Projects and Studies pages with explicitly curated chronological dates;
- downloads referenced images and documents locally;
- removes WordPress/Wayback chrome and rewrites internal links;
- generates a missing-asset report and audits local links.

## Regenerate

Run from the repository root. Python 3.11 or newer is recommended.

```sh
python3 -m pip install --target .cache/csip-migration-deps -r scripts/csip-requirements.txt
PYTHONPATH=.cache/csip-migration-deps python3 scripts/migrate_csip.py crawl
# Text-first build; does not download media:
PYTHONPATH=.cache/csip-migration-deps python3 scripts/migrate_csip.py build --text-only
PYTHONPATH=.cache/csip-migration-deps python3 scripts/migrate_csip.py audit

# Later, restore images and documents from the archive:
PYTHONPATH=.cache/csip-migration-deps python3 scripts/migrate_csip.py build
PYTHONPATH=.cache/csip-migration-deps python3 scripts/migrate_csip.py audit
```

`--text-only` preserves article text and captions, omits images, unwraps document and dead legacy links without deleting their visible text, and writes `scripts/csip-pending-media.json`. That manifest records deferred images (with candidates, alt text, captions, and page), deferred documents, unwrapped legacy links, and posts that only survived as excerpts. Running a normal `build` later attempts media recovery again and rewrites the manifest to reflect what remains missing.

Use `crawl-posts` or `crawl-legacy` instead of `crawl` to run only one inventory stage. `all` runs crawl, build, and audit. Pass `--text-only` to `all` for a text-only run.

The older migration preserves the homepage's `<!-- recent-writing:start -->` / `<!-- recent-writing:end -->` block. `linkedin-to-blog.py` regenerates only that block and the recent year navigation, so `Thinking by Artisanal Writing` and the `csip.sk` Archive do not overwrite each other.

Raw responses, inventories, asset mappings, and failure records live in the gitignored `.cache/csip/` directory. Every successful fetch is cached, so rebuilding does not redownload pages and completed assets. Delete only the relevant cache key if a fresh fetch is required.

## Internet Archive etiquette

Requests are sequential and default to one every 1.5 seconds plus server latency. 403, 408, 409, 425, 429, and 5xx responses use exponential backoff and respect `Retry-After` when provided. There is no concurrency or rate-limit bypass.

For a slower run:

```sh
CSIP_DELAY=5 PYTHONPATH=.cache/csip-migration-deps python3 scripts/migrate_csip.py crawl
```

`CSIP_MAX_RETRIES` controls the retry count (default: 6). Do not run separate crawler processes concurrently.

## Editorial metadata

Blog dates come from WordPress. Standalone WordPress pages did not expose useful publication dates, so `LEGACY` in `migrate_csip.py` contains curated dates. Year-only dates are approximate. The master thesis is listed in June 2014 and the bachelor thesis in June 2012.

Generated HTML is deterministic and may be regenerated after changing extraction or presentation rules. Make editorial changes to the generator or its metadata rather than maintaining conflicting manual edits in generated files.

## Tests

```sh
PYTHONPATH=.cache/csip-migration-deps python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

See `csip-migration-report.md` after a build for recovered counts and unavailable resources.
