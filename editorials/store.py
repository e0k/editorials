"""The archive on disk: one JSON file per month, one editorial per line.

An item looks like this:
  id        short hash of the URL
  pub       publication key (see sources.py)
  url       the article address
  title     headline, in the original language
  dek       subheadline, if any
  online    when it went online: "2026-11-21T21:19:00Z", a date, or null
  listed    the date the feed gave, kept only when it is an issue date
  seen      when this site first saw it
  backfill  true if found on a source's first run
  tries     how many times the article page was read to fill gaps
  date      optional manual override of the listed date, "YYYY-MM-DD"
  aliases   ids of old addresses of the same editorial (see fold_duplicates)
"""

import json
from collections import defaultdict
from pathlib import Path

DATA = Path("data")
ITEMS = DATA / "items"
HEALTH = DATA / "health.json"


def load_items():
    items = {}
    for path in sorted(ITEMS.glob("*.json")):
        for item in json.loads(path.read_text(encoding="utf-8")):
            items[item["id"]] = item
    return items


def _month(item):
    return (item.get("online") or item["seen"])[:7]


def _write_if_changed(path, text):
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


def save_items(items):
    groups = defaultdict(list)
    for item in items.values():
        groups[_month(item)].append(item)
    wanted = set()
    for month, group in groups.items():
        group.sort(key=lambda i: (i.get("online") or i["seen"], i["id"]), reverse=True)
        lines = ",\n".join(json.dumps(i, ensure_ascii=False, sort_keys=True) for i in group)
        path = ITEMS / f"{month}.json"
        wanted.add(path)
        _write_if_changed(path, "[\n" + lines + "\n]\n")
    for path in ITEMS.glob("*.json"):
        if path not in wanted:
            path.unlink()


def load_health():
    if HEALTH.exists():
        return json.loads(HEALTH.read_text(encoding="utf-8"))
    return {"sources": {}, "alerted": []}


def save_health(health):
    text = json.dumps(health, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    _write_if_changed(HEALTH, text)
