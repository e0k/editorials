"""Shared helpers: fetching, text cleanup, URLs and timestamps."""

import calendar
import email.utils
import hashlib
import re
import time
import unicodedata
from datetime import date, datetime, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (compatible; EditorialsIndex/1.0; "
    "+https://editorials.nb4.org/sources.html)"
)

# How many times an article page is read to fill a missing field.
MAX_TRIES = 3


def now_utc():
    return datetime.now(timezone.utc).replace(microsecond=0)


def fetch(url, timeout=30):
    """GET a URL, retrying once. Returns (response or None, error text or None)."""
    error = None
    for attempt in range(2):
        try:
            response = requests.get(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "*/*",
                    "Accept-Language": "en,pt;q=0.8,es;q=0.6",
                },
                timeout=timeout,
            )
        except requests.RequestException as exc:
            error = f"{type(exc).__name__}: {exc}"
            if attempt == 0:
                time.sleep(2)
            continue
        if response.status_code >= 500 and attempt == 0:
            time.sleep(2)
            continue
        return response, None
    return None, error


def norm(text):
    """Lowercase, strip accents and squeeze spaces, for comparisons."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).lower().strip()


def text_of(html):
    """Plain text from a fragment that may contain HTML."""
    if not html:
        return ""
    if "<" in html or "&" in html:
        html = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", html).strip()


def trim(text, limit=320):
    """Shorten long summaries at a word boundary."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "…"


def canonical_url(url):
    """One stable address per article: https, no query string, no fragment."""
    url = (url or "").strip()
    if "*" in url:  # Folha feed links are redirects: the address follows the last '*'.
        url = url.rsplit("*", 1)[1]
    if url.startswith("//"):
        url = "https:" + url
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    path = parts.path or "/"
    if len(path) > 1:
        path = path.rstrip("/")
    return f"https://{parts.netloc.lower()}{path}"


def item_id(url):
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]


_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_when(value, tz="UTC"):
    """Return an aware UTC datetime, a plain date, or None.

    Times without a zone are read in `tz`, the publication's own time zone.
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, date):
        return value
    elif isinstance(value, time.struct_time):
        moment = datetime.fromtimestamp(calendar.timegm(value), tz=timezone.utc)
    else:
        text = str(value).strip()
        if _DATE_ONLY.match(text):
            try:
                return date.fromisoformat(text)
            except ValueError:
                return None
        try:
            moment = datetime.fromisoformat(text)
        except ValueError:
            try:
                moment = email.utils.parsedate_to_datetime(text)
            except (TypeError, ValueError, IndexError):
                return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=ZoneInfo(tz))
    return moment.astimezone(timezone.utc).replace(microsecond=0)


def to_store(when):
    """Datetimes become '2026-11-21T21:19:00Z'; dates stay '2026-11-21'."""
    if when is None:
        return None
    if isinstance(when, datetime):
        return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return when.isoformat()
