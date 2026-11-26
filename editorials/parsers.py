"""Readers for feeds, editorial listing pages and article pages.

Every reader returns a list of dicts with: title, link, author, published, dek.
`published` is a UTC datetime, a date, a raw string (pages) or None.
"""

import json
import re
import xml.etree.ElementTree as ET
from urllib.parse import urljoin

import feedparser
from bs4 import BeautifulSoup

from .util import canonical_url, norm, parse_when, text_of, trim

GENERIC_TITLES = {"", "editorial", "editoriais", "editoriales", "opiniao", "opinion", "leia mais"}


def clean_dek(dek, title):
    dek = trim(text_of(dek))
    if norm(dek) == norm(title):
        return ""
    return dek


# Feeds ---------------------------------------------------------------------

def parse_feed(content):
    parsed = feedparser.parse(content)
    items = []
    for entry in parsed.entries:
        title = text_of(entry.get("title", ""))
        names = [a.get("name", "") for a in entry.get("authors", []) if a.get("name")]
        published = parse_when(entry.get("published_parsed") or entry.get("updated_parsed"))
        raw_date = (entry.get("published") or entry.get("updated") or "").strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
            published = parse_when(raw_date)  # a date with no time stays a plain date
        items.append({
            "title": title,
            "link": entry.get("link", ""),
            "author": ", ".join(names) or entry.get("author", ""),
            "published": published,
            "dek": clean_dek(entry.get("summary", ""), title),
        })
    return items or parse_news_sitemap(content)


def parse_news_sitemap(content):
    """Google News sitemaps: <url> blocks with a title and a publication date."""
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return []
    items = []
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] != "url":
            continue
        fields = {}
        for child in node.iter():
            fields[child.tag.rsplit("}", 1)[-1]] = (child.text or "").strip()
        items.append({
            "title": fields.get("title", ""),
            "link": fields.get("loc", ""),
            "author": "",
            "published": parse_when(fields.get("publication_date") or fields.get("lastmod")),
            "dek": "",
        })
    return items


# Listing pages ---------------------------------------------------------------

def parse_page(source, content):
    soup = BeautifulSoup(content, "html.parser")
    if source.parser == "nature":
        return _nature(soup, source.url)
    if source.parser == "folha":
        return _folha(soup, source.url)
    if source.parser == "elpais":
        return _elpais(soup, source.url)
    return _globo(soup, source.url, re.compile(source.link_pattern))


def _heading_text(node):
    heading = node.find(re.compile(r"^h[1-6]$"))
    return (heading or node).get_text(" ", strip=True)


def _time_in(node):
    if node is None:
        return ""
    tag = node.find("time")
    if tag is None:
        return ""
    return tag.get("datetime") or tag.get_text(" ", strip=True)


def _nature(soup, base):
    items = {}
    for article in soup.find_all("article"):
        link = article.find("a", href=re.compile(r"/articles/"))
        if not link:
            continue
        url = canonical_url(urljoin(base, link["href"]))
        title = _heading_text(link) if link.find(re.compile(r"^h[1-6]$")) else link.get_text(" ", strip=True)
        if not url or url in items or not title:
            continue
        summary = article.find(class_=re.compile(r"summary|description|standfirst"))
        items[url] = {
            "title": title,
            "link": url,
            "author": "",
            "published": _time_in(article),
            "dek": clean_dek(summary.get_text(" ", strip=True) if summary else "", title),
        }
    return list(items.values())


def _elpais(soup, base):
    """El País's editorials page: one <article> per editorial, with its time."""
    items = {}
    for article in soup.find_all("article"):
        heading = article.find(re.compile(r"^h[1-6]$"))
        link = heading.find("a", href=True) if heading else None
        if not link:
            continue
        url = canonical_url(urljoin(base, link["href"]))
        title = heading.get_text(" ", strip=True)
        if not url or url in items or not title:
            continue
        dek = article.find("p", class_="c_d")
        items[url] = {
            "title": title,
            "link": url,
            "author": "",
            "published": _time_in(article),
            "dek": clean_dek(dek.get_text(" ", strip=True) if dek else "", title),
        }
    return list(items.values())


def _folha(soup, base):
    pattern = re.compile(r"folha\.uol\.com\.br/opiniao/\d{4}/\d{2}/.+\.shtml")
    items = {}
    blocks = soup.find_all(class_=re.compile(r"^c-headline(--|$)"))
    for block in blocks:
        link = block.find("a", href=pattern)
        if not link:
            continue
        url = canonical_url(urljoin(base, link["href"]))
        heading = block.find(class_=re.compile(r"c-headline__title")) or block.find(re.compile(r"^h[1-6]$"))
        title = (heading or link).get_text(" ", strip=True)
        if not url or url in items or not title:
            continue
        standfirst = block.find(class_=re.compile(r"c-headline__standfirst"))
        items[url] = {
            "title": title,
            "link": url,
            "author": "",
            "published": _time_in(block),
            "dek": clean_dek(standfirst.get_text(" ", strip=True) if standfirst else "", title),
        }
    if not items:  # layout changed: fall back to every matching link
        for link in soup.find_all("a", href=pattern):
            url = canonical_url(urljoin(base, link["href"]))
            title = link.get_text(" ", strip=True)
            if url and title and url not in items:
                items[url] = {"title": title, "link": url, "author": "", "published": "", "dek": ""}
    return list(items.values())


def _globo(soup, base, pattern):
    """O Globo and Valor listing pages, both built on Globo's 'feed-post' blocks."""
    found = {}
    for link in soup.find_all("a", href=True):
        url = canonical_url(urljoin(base, link["href"]))
        if not url or not pattern.search(url):
            continue
        container = link.find_parent(class_=re.compile(r"^feed-post$|^feed-post-body$"))
        entry = found.setdefault(url, {"texts": [], "container": None})
        text = link.get_text(" ", strip=True)
        if "feed-post-link" in (link.get("class") or []):
            text = text or ""
            entry["texts"].insert(0, text)
        else:
            entry["texts"].append(text)
        if container is not None and entry["container"] is None:
            entry["container"] = container
    # When the page has feed-post blocks, links outside them are sidebars.
    if any(e["container"] is not None for e in found.values()):
        found = {u: e for u, e in found.items() if e["container"] is not None}
    items = []
    for url, entry in found.items():
        texts = [t for t in entry["texts"] if norm(t) not in GENERIC_TITLES]
        title = max(texts, key=len) if texts else ""
        dek = ""
        container = entry["container"]
        if container is not None:
            summary = container.find(class_=re.compile(r"resumo|summary"))
            if summary:
                dek = summary.get_text(" ", strip=True)
        items.append({
            "title": title,
            "link": url,
            "author": "",
            "published": "",  # these pages show relative times ("Há 3 horas")
            "dek": clean_dek(dek, title),
        })
    return items


# Article pages ---------------------------------------------------------------

def _meta(soup, *names):
    for name in names:
        for attr in ("property", "name", "itemprop"):
            tag = soup.find("meta", attrs={attr: name})
            if tag and (tag.get("content") or "").strip():
                return tag["content"].strip()
    return ""


def _jsonld_published(soup):
    def walk(node):
        if isinstance(node, dict):
            if node.get("datePublished"):
                return node["datePublished"]
            for value in node.values():
                found = walk(value)
                if found:
                    return found
        elif isinstance(node, list):
            for value in node:
                found = walk(value)
                if found:
                    return found
        return ""

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or script.get_text() or "")
        except (ValueError, TypeError):
            continue
        found = walk(data)
        if found:
            return found
    return ""


def _strip_site_name(title, source):
    for separator in (" | ", " - ", " — ", " – "):
        if separator in title:
            head, tail = title.rsplit(separator, 1)
            if any(norm(name) in norm(tail) for name in (source.short, source.name)):
                return head.strip()
    return title


def parse_article(source, content):
    """Headline, subheadline and publication time from an article's metadata."""
    soup = BeautifulSoup(content, "html.parser")
    title = _meta(soup, "og:title", "twitter:title")
    if not title:
        h1 = soup.find("h1")
        title = h1.get_text(" ", strip=True) if h1 else ""
    title = _strip_site_name(text_of(title), source)
    dek = ""
    if source.dek == "meta":
        dek = _meta(soup, "og:description", "twitter:description", "description")
    elif source.dek.startswith("css:"):
        node = soup.select_one(source.dek[4:])
        dek = node.get_text(" ", strip=True) if node else ""
    published = (
        _meta(soup, "article:published_time", "og:article:published_time", "datePublished",
              "parsely-pub-date", "publish-date", "sailthru.date")
        or _jsonld_published(soup)
        or _time_in(soup)
    )
    return {
        "title": title,
        "dek": clean_dek(dek, title),
        "published": parse_when(published, source.tz),
    }
