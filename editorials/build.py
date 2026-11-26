"""Build the static site into _site/: pages, data files and RSS feeds."""

import json
import shutil
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from . import store
from .dates import display_title, listed_date, reference_time, sort_time
from .sources import BY_KEY, COUNTRIES, ORDER, SOURCES
from .update import alerts_for
from .util import now_utc, parse_when

SITE_URL = "https://editorials.nb4.org"
OUT = Path("_site")
ASSETS = Path(__file__).resolve().parent.parent / "site"
DAYS = 7  # days shown at first, and added by "Show more"
FEED_SIZE = 100


def records_from(items):
    records = []
    for item in items.values():
        source = BY_KEY.get(item["pub"])
        if source is None:
            continue
        title = display_title(item)
        when = reference_time(item, source)
        day = listed_date(when, source)
        if item.get("date"):  # manual override
            day = parse_when(item["date"])
        if not title or day is None:
            continue  # still waiting for its article page to be read
        moment = sort_time(when)
        records.append({
            "id": item["id"],
            "pub": item["pub"],
            "date": day.isoformat(),
            "title": title,
            "dek": item.get("dek") or "",
            "url": item["url"],
            "ts": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
    # Newest day first; within a day, outlets in a fixed order, each outlet's
    # editorials together, earliest first.
    records.sort(key=lambda r: (ORDER[r["pub"]], r["ts"]))
    records.sort(key=lambda r: r["date"], reverse=True)
    return records


def long_date(day):
    return f"{day:%A} {day.day} {day:%B %Y}"


def render_list(records):
    """Same markup app.js produces, for the first screen and for no-JS readers."""
    groups = defaultdict(list)
    for r in records:
        groups[r["date"]].append(r)
    parts = []
    for day in sorted(groups, reverse=True):
        heading = long_date(datetime.fromisoformat(day))
        parts.append(f'<section class="day"><h2>{heading}</h2>')
        current = None
        for r in groups[day]:  # already in outlet order
            source = BY_KEY[r["pub"]]
            if r["pub"] != current:
                if current:
                    parts.append("</ol></div>")
                current = r["pub"]
                parts.append(f'<div class="outlet"><a class="pub" href="?pub={source.key}">'
                             f'{escape(source.name)}</a><ol>')
            dek = f'<p class="dek" lang="{source.lang}">{escape(r["dek"])}</p>' if r["dek"] else ""
            parts.append(
                f'<li class="item"><a class="headline" href="{escape(r["url"])}" lang="{source.lang}">'
                f'{escape(r["title"])}</a>{dek}</li>'
            )
        parts.append("</ol></div></section>")
    return "\n".join(parts)


def page(title, body, version):
    logo = (ASSETS / "logo.svg").read_text(encoding="utf-8").strip()
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<meta name="description" content="Editorials from {len(SOURCES)} newspapers and journals, by date of publication. Part of Nota Bene.">
<link rel="icon" href="https://www.nb4.org/apple-touch-icon.png">
<link rel="apple-touch-icon" href="https://www.nb4.org/apple-touch-icon.png">
<link rel="preload" href="fonts/source-serif-4-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="style.css?v={version}">
<link rel="alternate" type="application/rss+xml" title="Editorials: all publications" href="feed.xml">
</head>
<body>
<header class="site">
<div class="bar">
<a class="brand" href="https://www.nb4.org/" title="Nota Bene">{logo}</a>
<nav><a href="./">Editorials</a><a href="sources.html">Sources and feeds</a><a href="feed.xml">RSS</a></nav>
</div>
<h1><a href="./">Editorials</a></h1>
<p class="tagline">Editorials from {len(SOURCES)} newspapers and journals, by date of publication.</p>
</header>
{body}
<footer>
<p>Part of <a href="https://www.nb4.org/">Nota Bene</a>. Headlines link to each publisher's site.
Last update: {version.replace("T", " ").replace("Z", " UTC")}.</p>
</footer>
</body>
</html>
"""


def index_page(records, version):
    first = []
    if records:
        newest = date.fromisoformat(records[0]["date"])
        oldest_shown = (newest - timedelta(days=DAYS - 1)).isoformat()
        first = [r for r in records if r["date"] >= oldest_shown]
    body = f"""<div class="toolbar">
<p id="summary" class="summary" aria-live="polite">The last {DAYS} days</p>
<button id="toggle" class="toggle" type="button" aria-expanded="false" aria-controls="filters" hidden>Search and filter</button>
</div>
<form id="filters" class="filters" role="search" hidden>
<div class="row">
<label class="search"><span class="visually-hidden">Search headlines</span>
<input id="q" type="search" placeholder="Search headlines and subheadlines" autocomplete="off"></label>
</div>
<div class="row dates">
<label>From <input id="from" type="date"></label>
<label>To <input id="to" type="date"></label>
<button type="button" id="clear" class="link">Clear filters</button>
</div>
<div id="pubs" class="pubs" aria-label="Publications"></div>
</form>
<main id="results">
{render_list(first)}
</main>
<p class="more"><button id="more" type="button" hidden>Show more</button></p>
<script src="app.js?v={version}" defer></script>"""
    return page("Editorials · Nota Bene", body, version)


def sources_page(records, health, version, now):
    alerts = alerts_for(health, now)
    counts = defaultdict(int)
    newest = {}
    for r in records:
        counts[r["pub"]] += 1
        newest.setdefault(r["pub"], r["date"])
    rows = []
    for country, country_name in COUNTRIES.items():
        rows.append(f'<tr class="country"><th colspan="5">{country_name} '
                    f'<a href="feeds/{country}.xml">RSS</a></th></tr>')
        for source in (s for s in SOURCES if s.country == country):
            record = health["sources"].get(source.key, {})
            if source.key in alerts:
                status = f'<span class="bad">{escape(alerts[source.key].split(": ", 1)[1])}</span>'
            elif record.get("failures"):
                status = f'<span class="warn">Last check failed ({escape(record.get("error", ""))})</span>'
            elif record:
                status = '<span class="ok">Working</span>'
            else:
                status = "Not checked yet"
            rows.append(
                f'<tr><td><a href="{escape(source.home)}">{escape(source.name)}</a></td>'
                f'<td>{status}</td><td>{newest.get(source.key, "–")}</td>'
                f'<td class="num">{counts[source.key]}</td>'
                f'<td><a href="feeds/{source.key}.xml">RSS</a></td></tr>'
            )
    body = f"""<main class="prose">
<h2>Sources and feeds</h2>
<p>All editorials: <a href="feed.xml">feed.xml</a>. Each country and publication also has its own feed, listed below.</p>
<table class="sources">
<thead><tr><th>Publication</th><th>Status</th><th>Latest editorial</th><th class="num">In archive</th><th>Feed</th></tr></thead>
<tbody>
{chr(10).join(rows)}
</tbody>
</table>
<h3>How dates work</h3>
<p>Each editorial is listed under the date it was published online, in the publication's own
time zone. Papers often post the next day's editorials the evening before, so these dates can be
a day earlier than the print edition. The Lancet's feed gives only the issue date, so its editorials
are listed under the day this site first found them.</p>
</main>"""
    return page("Sources and feeds · Editorials · Nota Bene", body, version)


def rss(path, title, link, description, records, with_publication):
    entries = []
    for r in sorted(records, key=lambda r: r["ts"], reverse=True)[:FEED_SIZE]:
        source = BY_KEY[r["pub"]]
        heading = f'{r["title"]} ({source.name})' if with_publication else r["title"]
        summary = (f"<p>{escape(r['dek'])}</p>" if r["dek"] else "") + \
            f"<p>{escape(source.name)}</p>"
        moment = datetime.fromisoformat(r["ts"].replace("Z", "+00:00"))
        entries.append(f"""<item>
<title>{xml_escape(heading)}</title>
<link>{xml_escape(r["url"])}</link>
<guid isPermaLink="true">{xml_escape(r["url"])}</guid>
<pubDate>{format_datetime(moment)}</pubDate>
<category>{xml_escape(source.name)}</category>
<description>{xml_escape(summary)}</description>
</item>""")
    self_url = f"{SITE_URL}/{path.relative_to(OUT).as_posix()}"
    text = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
<title>{xml_escape(title)}</title>
<link>{xml_escape(link)}</link>
<description>{xml_escape(description)}</description>
<language>en</language>
<lastBuildDate>{format_datetime(datetime.now(timezone.utc))}</lastBuildDate>
<atom:link href="{xml_escape(self_url)}" rel="self" type="application/rss+xml"/>
{chr(10).join(entries)}
</channel>
</rss>
"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def run():
    now = now_utc()
    version = now.strftime("%Y-%m-%dT%H:%MZ")
    items = store.load_items()
    health = store.load_health()
    records = records_from(items)

    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ASSETS, OUT)
    (OUT / "logo.svg").unlink()  # it is written into each page instead
    (OUT / "data").mkdir()
    (OUT / ".nojekyll").write_text("")

    by_year = defaultdict(list)
    for r in records:
        by_year[r["date"][:4]].append(r)
    for year, group in by_year.items():
        (OUT / "data" / f"{year}.json").write_text(
            json.dumps(group, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    manifest = {
        "generated": version,
        "years": [{"year": y, "count": len(by_year[y])} for y in sorted(by_year, reverse=True)],
        "countries": [{"key": k, "name": v} for k, v in COUNTRIES.items()],
        "pubs": [{"key": s.key, "name": s.name, "country": s.country,
                  "lang": s.lang} for s in SOURCES],
    }
    (OUT / "data" / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")

    (OUT / "index.html").write_text(index_page(records, version), encoding="utf-8")
    (OUT / "sources.html").write_text(sources_page(records, health, version, now), encoding="utf-8")

    rss(OUT / "feed.xml", "Editorials", f"{SITE_URL}/",
        "Editorials from newspapers and journals in the US, UK, Brazil, Spain and Argentina.",
        records, with_publication=True)
    for key, name in COUNTRIES.items():
        rss(OUT / "feeds" / f"{key}.xml", f"Editorials: {name}", f"{SITE_URL}/?country={key}",
            f"Editorials from {name}.", [r for r in records if BY_KEY[r["pub"]].country == key],
            with_publication=True)
    for source in SOURCES:
        rss(OUT / "feeds" / f"{source.key}.xml", f"Editorials: {source.name}",
            f"{SITE_URL}/?pub={source.key}", f"Editorials from {source.name}.",
            [r for r in records if r["pub"] == source.key], with_publication=False)

    hidden = len(items) - len(records)
    print(f"Built {len(records)} editorials ({hidden} waiting for details) into {OUT}/")
