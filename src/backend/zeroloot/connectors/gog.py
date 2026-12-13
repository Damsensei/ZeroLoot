import re
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.parse import urljoin

from .base import Connector, ConnectorError, DiscoveredOffer, utc_date

URL = "https://www.gog.com/"
BANNER = {"giveaway-banner", "giveaway"}
VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


class BannerParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.page = False
        self.stack = []
        self.found = False
        self.title = ""
        self.text = []
        self.url = None
        self.image = None
        self.end = None

    def handle_starttag(self, tag, attrs):
        self.page = True
        a = {key: value or "" for key, value in attrs}
        if not self.stack:
            # « giveaway-banner » (ancienne page, LootScraper) ou bloc BEM
            # « giveaway » (styles .giveaway__image de la page actuelle).
            markers = {tag, a.get("id"), *a.get("class", "").split()}
            if self.found or not markers & BANNER:
                return
            self.found = True
        if tag not in VOID:
            self.stack.append(tag)
        href = urljoin(URL, a.get("href", ""))
        if re.fullmatch(
            r"https://(?:www\.)?gog\.com/(?:[a-zA-Z-]+/)?game/[\w-]+/?",
            href.split("?")[0],
        ):
            self.url = href.split("?")[0].rstrip("/")
        self.title = self.title or a.get("data-title") or a.get("title") or a.get("alt")
        if tag == "img" and a.get("src"):
            self.image = urljoin(URL, a["src"])
        for key in (
            "data-end-date",
            "data-end-time",
            "data-end",
            "end-date",
            "end-time",
            "datetime",
        ):
            if value := a.get(key):
                if value.isdecimal():
                    self.end = datetime.fromtimestamp(
                        int(value) / (1000 if len(value) == 13 else 1), UTC
                    )
                else:
                    self.end = utc_date(value)
                break

    def handle_endtag(self, tag):
        if self.stack and tag == self.stack[-1]:
            self.stack.pop()

    def handle_data(self, data):
        if self.stack and self.stack[-1] in ("a", "h1", "h2", "h3", "span", "strong"):
            self.text.append(data.strip())


class GogConnector(Connector):
    slug = "gog"
    name = "GOG"

    def discover(self) -> list[DiscoveredOffer]:
        parser = BannerParser()
        try:
            parser.feed(self.read(URL).decode())
            parser.close()
        except (ValueError, OverflowError, OSError, AssertionError):
            raise ConnectorError("Page GOG invalide") from None
        if not parser.page:
            raise ConnectorError("HTML GOG attendu")
        if not parser.found:
            return []
        title = parser.title or " ".join(parser.text).strip()
        if parser.stack or not title or not parser.url:
            raise ConnectorError("Bannière GOG incomplète")
        return [
            DiscoveredOffer(
                self.slug,
                parser.url.rsplit("/", 1)[1],
                title,
                "game",
                parser.url,
                image_url=parser.image,
                ends_at=parser.end,
            )
        ]
