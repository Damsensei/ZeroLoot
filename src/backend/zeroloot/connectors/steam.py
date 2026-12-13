import re

from .base import Connector, ConnectorError, DiscoveredOffer

STORE = "https://store.steampowered.com"
SEARCH = STORE + "/search/results/?maxprice=free&specials=1&json=1"
DETAILS = STORE + "/api/appdetails?appids={}&filters=price_overview"


def app_id(item: dict) -> str | None:
    value = str(item.get("id", ""))
    if re.fullmatch(r"[1-9][0-9]*", value):
        return value
    match = re.search(r"/apps/([1-9][0-9]*)/", item.get("logo") or "")
    return match[1] if match else None


class SteamConnector(Connector):
    """Combinaison category1 (recherche HTML) et json=1 non testée sur Steam."""

    slug = "steam"
    name = "Steam"

    def discover(self) -> list[DiscoveredOffer]:
        try:
            return self._offers()
        except (KeyError, TypeError, AttributeError):
            raise ConnectorError("Catalogue Steam invalide") from None

    def _offers(self) -> list[DiscoveredOffer]:
        candidates = {}
        for category, kind in ((998, "game"), (21, "dlc")):
            items = self.read_json(f"{SEARCH}&category1={category}")["items"]
            if not isinstance(items, list):
                raise TypeError
            for item in items:
                if (appid := app_id(item)) and item.get("name"):
                    candidates.setdefault(appid, (kind, item))
                if len(candidates) == 25:
                    break
            if len(candidates) == 25:
                break

        offers = []
        for index, (appid, (kind, item)) in enumerate(candidates.items()):
            if index:
                self.sleep(1.5)
            # Une seule tentative par candidat garantit le plafond de 25 appels.
            result = self.read_json(DETAILS.format(appid), retry=False)[appid]
            if result["success"] is not True:
                continue
            data = result.get("data") or {}
            price = data.get("price_overview") or {}
            # Steam renvoie parfois final == initial avec discount_percent 100 et
            # final_formatted "Free" (constaté le 14/12/2026) : seule la remise
            # de 100 % sur un produit payant fait foi.
            if price.get("discount_percent") == 100 and price.get("initial", 0) > 0:
                offers.append(
                    DiscoveredOffer(
                        self.slug,
                        appid,
                        item["name"],
                        kind,
                        f"{STORE}/app/{appid}/",
                        image_url=item.get("logo"),
                    )
                )
        return offers
