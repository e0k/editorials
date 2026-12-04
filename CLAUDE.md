# Editorials (editorials.nb4.org)

A static site listing editorials from 15 newspapers and journals, part of the blog Nota Bene (nb4.org). The interface is in English; headlines and subheadlines stay in their original language.

## How it runs

- `.github/workflows/update-site.yml` runs every hour at minute 17 (UTC), and on any code push to `main`. GitHub's own `schedule` trigger skips most runs, so a cron-job.org job (owner's account) starts the workflow through `workflow_dispatch` every hour at minute 17; `schedule` stays as a fallback. The job sends a fine-grained token limited to this repository (Actions read and write). The token has no expiration date. If it is revoked (for example after a breach at cron-job.org), the owner makes a new one and pastes it into the job's `Authorization` header. The job sends `X-GitHub-Api-Version: 2022-11-28`, which GitHub stops accepting on 10 Mar 2028; change it to a newer version before then.
- `python -m editorials update` reads every source, adds new editorials to `data/items/YYYY-MM.json` (one per line), reads article pages to fill gaps, and tracks source health in `data/health.json`. The workflow commits `data/` itself; don't hand-edit it unless fixing a specific item.
- `python -m editorials build` writes the site to `_site/`, which is deployed with GitHub Pages at `editorials.nb4.org` (DNS: CNAME `editorials` → `e0k.github.io`, HTTPS enforced). The old address `e0k.github.io/editorials/` redirects there.
- When a source has failed every run for 6 hours (at least two runs) or goes quiet for longer than its `stale_days`, the job opens a GitHub issue titled "Source health alert" and closes it on recovery.
- Changes are pushed straight to `main`; the site rebuilds on push.
- History before 26 Nov 2026 is in the private repository `e0k/editorials-c` (its Actions are disabled). This repository started from a single commit of the same files.

## Decisions (keep these unless the owner changes them)

- **Sources and order.** `SOURCES` in `editorials/sources.py` sets the order outlets appear in within each day: The New York Times, The Wall Street Journal, The Washington Post, Bloomberg; The Economist, Financial Times, Nature, The Lancet; O Estado de S. Paulo, Folha de S.Paulo, O Globo, Valor Econômico; El País, El Mundo; La Nación. Each outlet's editorials appear together, earliest first.
- **Names.** Always the full names above. "Financial Times" without "The". "O Estado de S. Paulo" has a space after "S."; "Folha de S.Paulo" does not.
- **Dates.** Each editorial is listed under its online publication date, in the outlet's own time zone. No print-edition rule, no Today/Tomorrow labels. Dates are recomputed from stored timestamps on every build. A single item can be overridden with `"date": "YYYY-MM-DD"` in its data line.
- **Earliest time wins.** Feeds sometimes give the time of the latest update (the WSJ does). The update keeps the earliest time ever seen for an item. WSJ blocks article pages from GitHub's servers, so WSJ times can't be checked there.
- **The Lancet.** Read from two feeds: the current issue and Online First (`lancet_online.xml`). Online First gives exact times, and editorials appear there days before their issue. An item found only in the current issue has just the issue date, so it is dated by when the site first saw it.
- **Subheadlines.** Show real subheadlines only, never article excerpts. Each source's `dek` setting says where they come from (`listed`, `meta`, `css:<selector>`, `none`). Bloomberg and The Lancet are `none` (their feeds carry captions or first paragraphs). El Mundo, O Globo, Valor and La Nación are read from the article page and shown only when present.
- **Home page.** Shows the last 7 days; "Show more" adds 7 more. Search, outlet/country filters and the date range sit behind a "Search and filter" button. Clicking an outlet's name filters to that outlet. Filters live in the URL (`?pub=wsj,ft&country=br&q=...&from=...&to=...`).
- **Look.** Matches nb4.org: background `#fff1e5`, Source Serif 4 (self-hosted in `site/fonts`, OFL), the Nota Bene logo (`site/logo.svg`, copied exactly from nb4.org) linking to nb4.org, sans-serif for small labels, red outlet names.
- **Feeds.** `feed.xml` (all), `feeds/<country>.xml`, `feeds/<outlet>.xml`. Custom feeds for any filter (e.g. `feed.xml?pub=wsj,ft`) would need a Cloudflare Worker, since GitHub Pages ignores query strings; set aside for now.

## Making changes

- Ask before writing a new script or tool the owner didn't ask for.
- Keep replies and any text on the site plain and concise.
- Test changes on sample data before pushing, then check the live site after the run.
- Cloud sessions run in the owner's Default environment, whose network allows `editorials.nb4.org`, `nb4.org` and `e0k.github.io`, so the live site can be fetched from a session. Other hosts are blocked unless added there.
- Commit messages: do not add `Claude-Session:` links or any other link to a chat session. A `Co-Authored-By` line is fine.
- What can't be done from a session: creating repositories, changing repository settings, and creating keys or secrets. The owner does those; give exact click-by-click steps.

## Open tasks (in suggested order)

1. **Check.** Whether some Lancet editorials appear in neither feed. Every editorial in both feeds starts with "[Editorial]", so the filter misses none there. The authored-by page (`https://www.thelancet.com/authored-by/The+Lancet`) refuses GitHub's servers, so this can only be compared by hand.

## Known behaviour

- Deploying runs in its own job (`deploy`, after `update`). When it ran as the last step of the same job, most runs failed with `No artifacts named "github-pages" were found`: the deploy looked for the artifact under a second after the upload. If that error comes back, data was already saved and the next run publishes.
- WSJ and Lancet article pages refuse requests from GitHub's servers (Lancet: HTTP 403, also for the authored-by page); Bloomberg article pages have no subheadline.
- Outlets sometimes move an editorial to a new address (a corrected headline changes the URL: The Economist, El País, Valor). Each run, `fold_duplicates` joins items from the same outlet and day that share a subheadline or have nearly the same headline (90% alike). It keeps the newest address and headline and the earliest time, and stores the old id in `aliases` so the old address is not added again.
- Valor Econômico does not print on weekends, so it has no editorials on Saturdays and Sundays. Its `stale_days=4` covers the gap.

## Ideas not done yet

- Topic tags across languages (would need a model to classify each editorial).
- Custom RSS feeds for any filter (e.g. `feed.xml?pub=wsj,ft`) via a Cloudflare Worker, since GitHub Pages ignores query strings.
