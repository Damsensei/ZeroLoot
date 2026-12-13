from urllib.parse import quote

from .base import Connector, ConnectorError, DiscoveredOffer, utc_date

URL = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions?locale=en-US&country=FR&allowCountries=FR"
STORE = "https://store.epicgames.com/en-US"


def product_url(item: dict) -> str:
    slug = item.get("productSlug")
    for mappings in (
        (item.get("catalogNs") or {}).get("mappings"),
        item.get("offerMappings"),
    ):
        if not slug:
            slug = next(
                (m["pageSlug"] for m in mappings or [] if m.get("pageSlug")), None
            )
    if slug:
        return f"{STORE}/p/{quote(slug.removesuffix('/home').strip('/'))}"
    return f"{STORE}/browse?q={quote(item['title'], safe='')}"


def promotion(item: dict) -> DiscoveredOffer | None:
    promos = item.get("promotions") or {}
    for key in ("promotionalOffers", "upcomingPromotionalOffers"):
        for group in promos.get(key) or []:
            for offer in group.get("promotionalOffers") or []:
                discount = (offer.get("discountSetting") or {}).get(
                    "discountPercentage"
                )
                if isinstance(discount, bool) or discount != 0:
                    continue
                images = {
                    i.get("type"): i.get("url") for i in item.get("keyImages") or []
                }
                category = (
                    (item.get("offerType") or "")
                    .upper()
                    .replace("_", "")
                    .replace("-", "")
                )
                return DiscoveredOffer(
                    "epic",
                    item["id"],
                    item["title"],
                    "dlc" if category in ("ADDON", "DLC") else "game",
                    product_url(item),
                    image_url=images.get("OfferImageWide") or images.get("Thumbnail"),
                    starts_at=utc_date(offer["startDate"]),
                    ends_at=utc_date(offer["endDate"]),
                )
    return None


class EpicConnector(Connector):
    slug = "epic"
    name = "Epic Games Store"

    def discover(self) -> list[DiscoveredOffer]:
        try:
            items = self.read_json(URL)["data"]["Catalog"]["searchStore"]["elements"]
            if not isinstance(items, list):
                raise TypeError
            return [result for item in items if (result := promotion(item))]
        except (TypeError, KeyError, ValueError, AttributeError):
            raise ConnectorError("Catalogue Epic invalide") from None
