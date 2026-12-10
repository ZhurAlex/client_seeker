"""Job feeds: official RSS of DOU and Djinni → list[Posting].

Both feeds are plain RSS 2.0 (title, link, description, pubDate) and differ only
in the URL, so one class with two instances is enough. A source with another
format (e.g. an API) would be a separate class with the same `fetch` method.

Fetching (network) and parsing (pure) are split, so parsing is tested on
saved feeds in tests/fixtures without network access.
"""

import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import httpx
from bs4 import BeautifulSoup

from client_seeker.models import Posting

USER_AGENT = "client-seeker/0.1"
TIMEOUT_SECONDS = 30


class RssSource:
    def __init__(self, name: str, url_template: str):
        self.name = name
        self.url_template = url_template

    def fetch(self, keyword: str) -> list[Posting]:
        url = self.url_template.format(keyword=keyword)
        response = httpx.get(
            url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS, follow_redirects=True
        )
        response.raise_for_status()
        return parse_feed(response.content, source=self.name, keyword=keyword)


SOURCES = [
    RssSource("dou", "https://jobs.dou.ua/vacancies/feeds/?category={keyword}"),
    RssSource("djinni", "https://djinni.co/jobs/rss/?primary_keyword={keyword}"),
]


def parse_feed(xml: bytes, source: str, keyword: str) -> list[Posting]:
    root = ET.fromstring(xml)
    postings = []
    for item in root.iter("item"):
        if not _matches_keyword(item, keyword):
            continue
        postings.append(
            Posting(
                source=source,
                link=item.findtext("link", "").strip(),
                title=html_to_text(item.findtext("title", "")),  # DOU titles are HTML-escaped twice
                text=html_to_text(item.findtext("description", "")),
                published_at=_parse_date(item.findtext("pubDate")),
            )
        )
    return postings


def html_to_text(html: str) -> str:
    return BeautifulSoup(html, "html.parser").get_text("\n", strip=True)


def _matches_keyword(item: ET.Element, keyword: str) -> bool:
    """Guard against a feed that ignores the filter.

    Djinni returns postings from all categories for an unknown keyword, but tags
    each item with its category, so items from other categories are dropped.
    DOU items have no category tag (and DOU returns an empty feed for an unknown
    category), so they pass.
    """
    categories = [c.text.strip().lower() for c in item.findall("category") if c.text and c.text.strip()]
    return not categories or keyword.lower() in categories


def _parse_date(value: str | None):
    if not value:
        return None
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
