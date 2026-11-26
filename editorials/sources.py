"""The publications, where their editorials come from, and how to read them.

Each source is read either from a feed or from its editorial listing page.
The order of SOURCES is the order outlets appear in within each day.

Dates: every editorial is listed under the date it was published online, in
the publication's own time zone. Dates are worked out again from the stored
timestamps on every build, so a change here applies to the whole archive.

Subheadlines (`dek`):
  "listed"   use the one in the feed or listing page
  "meta"     read the article page's description tag
  "css:..."  read this element on the article page; nothing if it is absent
  "none"     never show one
"""

from dataclasses import dataclass
from typing import Callable, Optional

from .util import norm

COUNTRIES = {
    "us": "United States",
    "uk": "United Kingdom",
    "br": "Brazil",
    "es": "Spain",
    "ar": "Argentina",
}


def author_has(*words):
    return lambda item: all(w in norm(item["author"]) for w in words)


def author_is(name):
    return lambda item: norm(item["author"]) == norm(name)


def title_starts(prefix):
    return lambda item: norm(item["title"]).startswith(norm(prefix))


@dataclass
class Source:
    key: str
    name: str
    short: str  # only used to recognise the site name in page titles
    country: str
    lang: str
    tz: str
    url: str
    home: str
    kind: str = "feed"  # "feed" or "page"
    keep: Optional[Callable] = None  # filter for feeds that mix in other content
    parser: str = ""  # page reader: "nature", "folha", "elpais" or "globo"
    link_pattern: str = ""  # for the "globo" reader
    join_feed: str = ""  # feed that supplies exact times for a page's links
    extra_feeds: tuple = ()  # more feeds read for the same source, after `url`
    # "issue" when a feed gives some items only the issue date: those dates are
    # kept as the issue date, and full timestamps as the publication time.
    feed_time: str = "online"
    check_time: bool = False  # confirm the publication time on the article page
    dek: str = "listed"  # where the subheadline comes from, see above
    title_prefix: str = ""  # text to strip from the start of headlines
    stale_days: int = 2  # alert when nothing new arrives for this long
    timeout: int = 30


SOURCES = [
    # United States
    Source(
        key="nyt", name="The New York Times", short="NYT", country="us",
        lang="en", tz="America/New_York",
        url="https://www.nytimes.com/svc/collections/v1/publish/https://www.nytimes.com/section/opinion/editorials/rss.xml",
        home="https://www.nytimes.com/section/opinion/editorials",
        stale_days=14,  # the board publishes only a few times a week
    ),
    Source(
        key="wsj", name="The Wall Street Journal", short="WSJ", country="us",
        lang="en", tz="America/New_York",
        url="https://feeds.content.dowjones.io/public/rss/RSSOpinion",
        home="https://www.wsj.com/news/types/review-outlook-u-s",
        keep=author_has("editorial board"),
        # The feed gives the time of the latest update. WSJ blocks article pages
        # from GitHub's servers, so the hourly check keeps the earliest time seen.
        stale_days=3,
    ),
    Source(
        key="wapo", name="The Washington Post", short="Washington Post", country="us",
        lang="en", tz="America/New_York",
        url="https://www.washingtonpost.com/arcio/rss/author/Editorial-Board",
        home="https://www.washingtonpost.com/opinions/the-posts-view/",
        stale_days=3, timeout=60,  # this feed answers slowly
    ),
    Source(
        key="bloomberg", name="Bloomberg", short="Bloomberg", country="us",
        lang="en", tz="America/New_York",
        url="https://www.bloomberg.com/authors/ASB62QVt-d0/the-editors.rss",
        home="https://www.bloomberg.com/opinion/authors/ASB62QVt-d0/the-editors",
        dek="none",  # the feed's summaries are photo captions
        stale_days=5,
    ),
    # United Kingdom
    Source(
        key="economist", name="The Economist", short="The Economist", country="uk",
        lang="en", tz="Europe/London",
        url="https://www.economist.com/leaders/rss.xml",
        home="https://www.economist.com/topics/leaders",
        stale_days=9,
    ),
    Source(
        key="ft", name="Financial Times", short="FT", country="uk",
        lang="en", tz="Europe/London",
        url="https://www.ft.com/ft-view?format=rss",
        home="https://www.ft.com/ft-view",
        stale_days=3,
    ),
    Source(
        key="nature", name="Nature", short="Nature", country="uk",
        lang="en", tz="Europe/London", kind="page", parser="nature",
        url="https://www.nature.com/nature/articles?type=editorial",
        home="https://www.nature.com/nature/articles?type=editorial",
        stale_days=10,
    ),
    Source(
        key="lancet", name="The Lancet", short="The Lancet", country="uk",
        lang="en", tz="Europe/London",
        # The current issue gives items that came out with the issue only the
        # issue date. Online First gives exact times, and has each editorial
        # days before its issue.
        url="https://www.thelancet.com/rssfeed/lancet_current.xml",
        extra_feeds=("https://www.thelancet.com/rssfeed/lancet_online.xml",),
        home="https://www.thelancet.com/authored-by/The+Lancet",
        keep=title_starts("[editorial]"), title_prefix="[Editorial]",
        feed_time="issue", dek="none",  # the feed's summaries are first paragraphs
        stale_days=10,
    ),
    # Brazil
    Source(
        key="estadao", name="O Estado de S. Paulo", short="Estadão", country="br",
        lang="pt", tz="America/Sao_Paulo",
        url="https://www.estadao.com.br/arc/outboundfeeds/feeds/rss/sections/opiniao/",
        home="https://www.estadao.com.br/opiniao/",
        keep=author_has("notas", "informa"), dek="meta",
    ),
    Source(
        key="folha", name="Folha de S.Paulo", short="Folha", country="br",
        lang="pt", tz="America/Sao_Paulo", kind="page", parser="folha",
        url="https://www1.folha.uol.com.br/opiniao/editoriais/",
        home="https://www1.folha.uol.com.br/opiniao/editoriais/",
        join_feed="https://feeds.folha.uol.com.br/opiniao/rss091.xml",
    ),
    Source(
        key="oglobo", name="O Globo", short="O Globo", country="br",
        lang="pt", tz="America/Sao_Paulo", kind="page", parser="globo",
        url="https://oglobo.globo.com/opiniao/editorial/",
        home="https://oglobo.globo.com/opiniao/editorial/",
        link_pattern=r"oglobo\.globo\.com/opiniao/editorial/.+\.ghtml",
        dek="css:.content-head__subtitle",
    ),
    Source(
        key="valor", name="Valor Econômico", short="Valor", country="br",
        lang="pt", tz="America/Sao_Paulo", kind="page", parser="globo",
        url="https://valor.globo.com/autores/editorial/",
        home="https://valor.globo.com/autores/editorial/",
        link_pattern=r"valor\.globo\.com/opiniao/.+\.ghtml",
        dek="css:.content-head__subtitle", stale_days=4,
    ),
    # Spain
    Source(
        key="elpais", name="El País", short="El País", country="es",
        lang="es", tz="Europe/Madrid", kind="page", parser="elpais",
        # The editorials page lists only editorials. The opinion feed also
        # credits photo galleries and other pieces to "EL PAÍS".
        url="https://elpais.com/opinion/editoriales/",
        home="https://elpais.com/opinion/editoriales/",
    ),
    Source(
        key="elmundo", name="El Mundo", short="El Mundo", country="es",
        lang="es", tz="Europe/Madrid",
        url="https://www.elmundo.es/rss/googlenews/opinion/editorial.xml",
        home="https://www.elmundo.es/opinion/editorial.html",
        dek="css:.ue-c-article__standfirst",  # only some editorials have one
    ),
    # Argentina
    Source(
        key="lanacion", name="La Nación", short="La Nación", country="ar",
        lang="es", tz="America/Argentina/Buenos_Aires",
        url="https://www.lanacion.com.ar/arc/outboundfeeds/rss/category/editoriales/?outputType=xml",
        home="https://www.lanacion.com.ar/editoriales/",
        dek='css:h2[class*="--bajada"]',
    ),
]

BY_KEY = {source.key: source for source in SOURCES}
ORDER = {source.key: n for n, source in enumerate(SOURCES)}
