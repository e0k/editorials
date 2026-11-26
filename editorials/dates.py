"""Which date an editorial is listed under."""

import re
from datetime import date, datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .util import MAX_TRIES, parse_when


def reference_time(item, source):
    """The moment the date is based on, or None while it is still unknown.

    Order: the publication time the publisher gives; for The Lancet, whose feed
    carries the issue date, the time the site first saw the item (the issue date
    for items found on the first run); for anything else, the first-seen time
    once the article page has been tried and gave no time.
    """
    online = parse_when(item.get("online"))
    if online:
        return online
    if item.get("backfill") and item.get("listed"):
        return parse_when(item["listed"])
    if source.feed_time == "issue" or item.get("tries", 0) >= MAX_TRIES:
        return parse_when(item["seen"])
    return None


def listed_date(when, source):
    """The publication date, in the publication's own time zone."""
    if when is None:
        return None
    if not isinstance(when, datetime):  # a plain date is used as it is
        return when
    return when.astimezone(ZoneInfo(source.tz)).date()


def display_title(item):
    """The headline, or one made from the link when the page never gave one."""
    if item.get("title"):
        return item["title"]
    if item.get("tries", 0) < MAX_TRIES:
        return ""
    slug = urlsplit(item["url"]).path.rstrip("/").rsplit("/", 1)[-1]
    slug = re.sub(r"\.(g?html|shtml|htm)$", "", slug)
    slug = re.sub(r"-\d+$", "", slug)
    words = slug.replace("-", " ").strip()
    return words[:1].upper() + words[1:]


def sort_time(when):
    """A datetime for ordering items within a day."""
    if isinstance(when, datetime):
        return when
    if isinstance(when, date):
        return datetime(when.year, when.month, when.day, 12, tzinfo=ZoneInfo("UTC"))
    return datetime(1970, 1, 1, tzinfo=ZoneInfo("UTC"))
