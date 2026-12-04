"""The hourly job: read every source, add new editorials, fill gaps, check health."""

import os
import re
import time
from datetime import datetime, timedelta
from difflib import SequenceMatcher

import requests

from . import store
from .dates import listed_date, reference_time
from .parsers import GENERIC_TITLES, parse_article, parse_feed, parse_page
from .sources import BY_KEY, SOURCES
from .util import MAX_TRIES, canonical_url, fetch, item_id, norm, now_utc, parse_when, to_store

ENRICH_PER_RUN = 80  # article pages read per run, at most
ENRICH_SECONDS = 300  # and for at most this long
FAILING_HOURS = 6  # alert when a source has failed every run for this long
ISSUE_TITLE = "Source health alert"
SAME_TITLE = 0.9  # headlines this alike, same outlet and day, are one editorial
SCHEMA = 2  # bump to re-run migrate() on the stored archive


def collect(source):
    """Read one source. Returns its editorials, or raises with the reason."""
    if source.kind == "feed":
        raw = []
        for number, url in enumerate((source.url, *source.extra_feeds)):
            name = "" if number == 0 else f"{url.rsplit('/', 1)[-1]}: "
            response, error = fetch(url, source.timeout)
            if response is None:
                raise RuntimeError(name + error)
            if response.status_code != 200:
                raise RuntimeError(f"{name}HTTP {response.status_code}")
            items = parse_feed(response.content)
            if not items:
                raise RuntimeError(f"{name}the feed had no items")
            raw.extend(items)
        return [r for r in raw if source.keep(r)] if source.keep else raw

    response, error = fetch(source.url, source.timeout)
    if response is None:
        raise RuntimeError(error)
    if response.status_code != 200:
        raise RuntimeError(f"HTTP {response.status_code}")

    raw = parse_page(source, response.content)
    if not raw:
        raise RuntimeError("no editorial links found on the page")
    for r in raw:
        r["published"] = parse_when(r["published"], source.tz)
    if source.join_feed:  # exact times and subheadlines, matched by URL
        feed_response, _ = fetch(source.join_feed, source.timeout)
        if feed_response is not None and feed_response.status_code == 200:
            by_url = {canonical_url(f["link"]): f for f in parse_feed(feed_response.content)}
            for r in raw:
                twin = by_url.get(canonical_url(r["link"]))
                if twin:
                    r["published"] = twin["published"] or r["published"]
                    r["dek"] = r["dek"] or twin["dek"]
    return raw


def clean_title(title, source):
    title = (title or "").strip()
    if source.title_prefix and norm(title).startswith(norm(source.title_prefix)):
        title = title[len(source.title_prefix):].strip()
    return "" if norm(title) in GENERIC_TITLES else title


def merge(source, raw, items, now, first_run):
    """Add new editorials and refresh known ones. Returns how many were new."""
    new = 0
    aliases = {old for item in items.values() for old in item.get("aliases", [])}
    for r in raw:
        url = canonical_url(r["link"])
        if not url:
            continue
        key = item_id(url)
        if key in aliases:  # an old address of an editorial already kept
            continue
        title = clean_title(r["title"], source)
        published = r["published"]
        if source.feed_time == "online":
            online, listed = published, None
        elif isinstance(published, datetime):  # an issue feed with a full timestamp
            online, listed = published, None
        else:  # an issue feed with only the issue date
            online, listed = None, published
        dek = r["dek"] if source.dek == "listed" else ""
        known = items.get(key)
        if known:
            if title:  # papers retitle editorials; keep the current headline
                known["title"] = title
            if dek:
                known["dek"] = dek
            if online:
                stored = parse_when(known.get("online"))
                # Keep the earliest time seen: later ones are usually updates.
                if stored is None or (isinstance(online, datetime) and
                                      isinstance(stored, datetime) and online < stored):
                    known["online"] = to_store(online)
            if listed and not known.get("listed"):
                known["listed"] = to_store(listed)
            continue
        items[key] = {
            "id": key,
            "pub": source.key,
            "url": url,
            "title": title,
            "dek": dek,
            "online": to_store(online),
            "listed": to_store(listed),
            "seen": to_store(now),
            "backfill": first_run,
            "tries": 0,
        }
        new += 1
    return new


def _alike(a, b):
    if a.get("dek") and norm(a["dek"]) == norm(b.get("dek")):
        return True
    words = lambda t: re.sub(r"\W+", " ", norm(t)).strip()
    ta, tb = words(a.get("title")), words(b.get("title"))
    return bool(ta and tb) and SequenceMatcher(None, ta, tb).ratio() >= SAME_TITLE


def _earliest(a, b):
    ta, tb = parse_when(a), parse_when(b)
    if ta is None or tb is None:
        return a or b
    if isinstance(ta, datetime) and isinstance(tb, datetime):
        return a if ta <= tb else b
    return a if isinstance(ta, datetime) else b  # a full time beats a bare date


def fold_duplicates(items):
    """Join editorials an outlet moved to a new address (a corrected headline
    changes the URL). Same outlet, same day, and the same subheadline or
    nearly the same headline: keep the newest address and headline, the
    earliest time, and remember the old id so the old address is not added
    again. Returns how many were joined."""
    groups = {}
    for item in items.values():
        source = BY_KEY.get(item["pub"])
        if source is None:
            continue
        day = item.get("date") or listed_date(reference_time(item, source), source)
        if day:
            groups.setdefault((item["pub"], str(day)), []).append(item)
    joined = 0
    for group in groups.values():
        # Newest first: the address seen last is the current one.
        group.sort(key=lambda i: (i["seen"], i.get("online") or ""), reverse=True)
        kept = []
        for item in group:
            keep = next((k for k in kept if _alike(k, item)), None)
            if keep is None:
                kept.append(item)
                continue
            keep["online"] = _earliest(keep.get("online"), item.get("online"))
            keep["seen"] = min(keep["seen"], item["seen"])
            keep["backfill"] = item.get("backfill", keep.get("backfill"))
            for field in ("title", "dek", "listed", "date"):
                if not keep.get(field) and item.get(field):
                    keep[field] = item[field]
            keep["aliases"] = sorted(set(keep.get("aliases", []) + item.get("aliases", []) + [item["id"]]))
            del items[item["id"]]
            print(f"{item['pub']}: joined {item['url']} into {keep['url']}")
            joined += 1
    return joined


def gaps(item):
    source = BY_KEY.get(item["pub"])
    if source is None:
        return []
    missing = []
    if not item.get("title"):
        missing.append("title")
    if not item.get("online") or (source.check_time and not item.get("checked")):
        missing.append("time")
    if not item.get("dek") and source.dek not in ("listed", "none") and not item.get("dek_read"):
        missing.append("dek")
    return missing


def enrich(items):
    """Read article pages to fill missing headlines, times and subheadlines."""
    waiting = [i for i in items.values() if gaps(i) and i.get("tries", 0) < MAX_TRIES]
    # Missing headlines first, then missing times (they decide the date), newest first.
    waiting.sort(key=lambda i: i["seen"], reverse=True)
    waiting.sort(key=lambda i: ("title" not in gaps(i), "time" not in gaps(i)))
    started = time.time()
    done = 0
    for item in waiting:
        if done >= ENRICH_PER_RUN or time.time() - started > ENRICH_SECONDS:
            break
        source = BY_KEY.get(item["pub"])
        if source is None:
            continue
        done += 1
        item["tries"] = item.get("tries", 0) + 1
        response, _ = fetch(item["url"], source.timeout)
        if response is None or response.status_code != 200:
            continue
        meta = parse_article(source, response.content)
        if not item.get("title") and meta["title"]:
            item["title"] = clean_title(meta["title"], source)
        if source.dek not in ("listed", "none"):
            item["dek"] = meta["dek"]  # empty when the page has no subheadline
            item["dek_read"] = True
        published = meta["published"]
        stored = parse_when(item.get("online"))
        if published and (stored is None or (isinstance(published, datetime) and
                                             isinstance(stored, datetime) and published < stored)):
            item["online"] = to_store(published)
        if source.check_time:
            item["checked"] = True
        time.sleep(0.5)
    return done


def alerts_for(health, now):
    found = {}
    for source in SOURCES:
        record = health["sources"].get(source.key)
        if not record:
            continue
        # Timed, not counted: GitHub skips many scheduled runs, so a count of
        # failed runs says little about how long a source has been down.
        failing_since = parse_when(record.get("failing_since"))
        if (record.get("failures", 0) >= 2 and failing_since
                and now - failing_since >= timedelta(hours=FAILING_HOURS)):
            hours = int((now - failing_since).total_seconds() // 3600)
            found[source.key] = (
                f"**{source.name}**: failing for {hours} hours, {record['failures']} runs in a row "
                f"({record.get('error') or 'unknown error'})"
            )
            continue
        last_new = parse_when(record.get("last_new"))
        if last_new and now - last_new > timedelta(days=source.stale_days):
            days = (now - last_new).days
            found[source.key] = f"**{source.name}**: no new editorials for {days} days"
    return found


def sync_issue(found, health):
    """Keep one GitHub issue open while any source needs attention."""
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        return
    api = f"https://api.github.com/repos/{repo}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    try:
        listing = requests.get(f"{api}/issues", headers=headers,
                               params={"state": "open", "per_page": 100}, timeout=30)
        listing.raise_for_status()
        issue = next((i for i in listing.json()
                      if i["title"] == ISSUE_TITLE and "pull_request" not in i), None)
        previous = set(health.get("alerted", []))
        if found:
            body = ("These sources need a look. This issue closes by itself when they recover.\n\n"
                    + "\n".join(f"- {line}" for line in found.values())
                    + "\n\nDetails: the site's Sources page.")
            if issue is None:
                requests.post(f"{api}/issues", headers=headers, timeout=30,
                              json={"title": ISSUE_TITLE, "body": body}).raise_for_status()
            else:
                requests.patch(f"{api}/issues/{issue['number']}", headers=headers, timeout=30,
                               json={"body": body}).raise_for_status()
                added = [found[k] for k in found if k not in previous]
                if added:  # comments notify, edits do not
                    requests.post(f"{api}/issues/{issue['number']}/comments", headers=headers,
                                  timeout=30,
                                  json={"body": "New:\n" + "\n".join(f"- {a}" for a in added)})
        elif issue is not None:
            requests.post(f"{api}/issues/{issue['number']}/comments", headers=headers, timeout=30,
                          json={"body": "All sources are working again."})
            requests.patch(f"{api}/issues/{issue['number']}", headers=headers, timeout=30,
                           json={"state": "closed"})
        health["alerted"] = sorted(found)
    except requests.RequestException as exc:
        print(f"Could not update the health issue: {exc}")


def migrate(items, health):
    """One-off fixes to the stored archive when the rules change."""
    if health.get("schema", 1) < 2:
        # Subheadlines: drop excerpts kept by the old rules and read pages again.
        # Times: check WSJ times against article pages.
        for item in items.values():
            source = BY_KEY.get(item["pub"])
            if source is None:
                continue
            if source.dek != "listed":
                item["dek"] = ""
                item.pop("dek_read", None)
                item["tries"] = 0
            if source.check_time:
                item.pop("checked", None)
                item["tries"] = 0
    health["schema"] = SCHEMA


def run():
    now = now_utc()
    items = store.load_items()
    health = store.load_health()
    migrate(items, health)
    for source in SOURCES:
        record = health["sources"].setdefault(source.key, {"failures": 0})
        first_run = "since" not in record
        try:
            raw = collect(source)
        except Exception as exc:  # one broken source must not stop the others
            record["failures"] = record.get("failures", 0) + 1
            record.setdefault("failing_since", to_store(now))
            record["error"] = re.sub(r"\s+", " ", str(exc))[:200]
            print(f"{source.key}: FAILED ({record['error']})")
            continue
        new = merge(source, raw, items, now, first_run)
        record["failures"] = 0
        record["error"] = ""
        record.pop("failing_since", None)
        record.setdefault("since", to_store(now))
        if new or first_run:
            record["last_new"] = to_store(now)
        print(f"{source.key}: {len(raw)} editorials listed, {new} new")
    enriched = enrich(items)
    print(f"Article pages read: {enriched}")
    fold_duplicates(items)
    found = alerts_for(health, now)
    for line in found.values():
        print("ALERT", line)
    sync_issue(found, health)
    if not os.environ.get("GITHUB_TOKEN"):
        health["alerted"] = sorted(found)
    store.save_items(items)
    store.save_health(health)
