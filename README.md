# Editorials

A list of editorials from 15 newspapers and journals, by date of publication, with search, filters and RSS feeds. It updates itself on GitHub and is published with GitHub Pages at https://editorials.nb4.org.

## What's here

- `editorials/sources.py`: the publications, where each one is read from, and its date rule. Most changes start here.
- `editorials/update.py`: the hourly job. It reads every source, adds new editorials, reads article pages to fill missing details, and checks that each source still works.
- `editorials/build.py`: builds the site, the data files and the RSS feeds.
- `site/`: the page's script (`app.js`) and styles (`style.css`).
- `data/items/`: the archive, one file per month. The hourly job writes here.
- `data/health.json`: when each source last worked and last had something new.
- `.github/workflows/update-site.yml`: runs everything every hour.

## Dates, order and subheadlines

- **Dates:** each editorial is listed under the date it was published online, in the publication's own time zone. For the WSJ, whose feed gives the time of the latest update, the site also reads the article page to get the original publication time.
- **Order:** within a day, outlets always appear in the order of `SOURCES` in `editorials/sources.py`, each outlet's editorials together, earliest first.
- **Subheadlines:** each source's `dek` setting says where its subheadline comes from: the feed, the page's description tag, or a specific element on the article page. When there is none, nothing is shown. Bloomberg and The Lancet are set to `none`; if they start using subheadlines, point their setting at the right element.

To move a single editorial to another date, add `"date": "2026-11-21"` to its line in `data/items/`.

## Health alerts

When a source fails six runs in a row, or has nothing new for longer than its `stale_days`, the job opens an issue in this repository called "Source health alert", and GitHub notifies you. The issue closes by itself when the source recovers. The Sources page on the site shows the same status.

## Running it on your computer

```
pip install -r requirements.txt
python -m editorials update
python -m editorials build
```

Then open `_site/index.html` through a local server, for example `python -m http.server -d _site`.

## If updates stop

- Check the Actions tab for failed runs.
- GitHub pauses scheduled jobs in repositories with no activity for 60 days. The hourly data commits should count as activity, but if updates stop, check whether the workflow was disabled and turn it back on.
