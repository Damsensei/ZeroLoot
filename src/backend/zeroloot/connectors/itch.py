"""itch.io : flux RSS officiel des soldes (https://itch.io/docs/api/overview).

Seul `https://itch.io/games/on-sale.xml` est utilisé (testé le 14/12/2026).
Une offre est retenue si la remise est de 100 % sur un jeu payant
(`discountpercent` 100, `price` nul et `fullPrice` non nul). Le flux ne liste
qu'une partie des soldes : la découverte itch.io est partielle.
"""

import re
import xml.etree.ElementTree as ET
from datetime import UTC
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from .base import Connector, ConnectorError, DiscoveredOffer

URL = "https://itch.io/games/on-sale.xml"
PRICE = re.compile(r"[^0-9.,]")


def amount(value: str | None) -> float | None:
    digits = PRICE.sub("", value or "").replace(",", ".")
    try:
        return float(digits) if digits else None
    except ValueError:
        return None


def sale_end(value: str | None):
    if not value:
        return None
    try:
        date = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return date.astimezone(UTC) if date.tzinfo else date.replace(tzinfo=UTC)


def official_link(value: str | None) -> str | None:
    if not value:
        return None
    parts = urlsplit(value.strip())
    host = parts.hostname or ""
    if parts.scheme != "https" or not (host == "itch.io" or host.endswith(".itch.io")):
        return None
    return f"https://{host}{parts.path}".rstrip("/")


class ItchConnector(Connector):
    slug = "itch"
    name = "itch.io"

    def discover(self) -> list[DiscoveredOffer]:
        try:
            root = ET.fromstring(self.read(URL))
        except ET.ParseError:
            raise ConnectorError("Flux itch.io invalide") from None
        channel = root.find("channel")
        if root.tag != "rss" or channel is None:
            raise ConnectorError("Flux itch.io invalide")
        offers = {}
        for item in channel.findall("item"):
            if (item.findtext("discountpercent") or "").strip() != "100":
                continue
            full, price = (
                amount(item.findtext("fullPrice")),
                amount(item.findtext("price")),
            )
            if not full or price not in (None, 0):
                continue
            link = official_link(item.findtext("link") or item.findtext("guid"))
            title = (
                item.findtext("plainTitle") or item.findtext("title") or ""
            ).strip()
            if not link or not title:
                continue
            image = (item.findtext("imageurl") or "").strip() or None
            offers[link] = DiscoveredOffer(
                self.slug,
                link.removeprefix("https://"),
                title,
                "game",
                link,
                image_url=image if image and image.startswith("https://") else None,
                ends_at=sale_end(item.findtext("saleends")),
            )
        return list(offers.values())
