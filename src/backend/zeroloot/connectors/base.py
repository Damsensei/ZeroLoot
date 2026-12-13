import json
import time
import urllib.request
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http.client import HTTPException
from importlib.metadata import PackageNotFoundError, version
from urllib.error import HTTPError

LIMIT = 5 * 1024 * 1024


@dataclass(frozen=True)
class DiscoveredOffer:
    platform: str
    external_id: str
    title: str
    kind: str
    url: str
    ownership: str = "permanent"
    license_platform: str | None = None
    image_url: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class ConnectorError(Exception):
    pass


class ConnectorDegraded(ConnectorError):
    pass


def fetch_public(url: str) -> bytes:
    try:
        release = version("zeroloot")
    except PackageNotFoundError:
        release = "0.1.0"
    request = urllib.request.Request(
        url, headers={"User-Agent": f"ZeroLoot/{release} (+self-hosted)"}
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read(LIMIT + 1)


def check_response(body: bytes) -> bytes:
    if len(body) > LIMIT:
        raise ConnectorError("Réponse trop volumineuse")
    if body.lstrip().startswith(b"<"):
        lower = body.lower()
        if any(
            marker in lower
            for marker in (
                b"cf-chl-",
                b"just a moment...",
                b"verify you are human",
                b"<title>captcha",
                b">captcha<",
                b"complete the captcha",
                b"challenge-platform",
                b"g-recaptcha",
                b"h-captcha",
            )
        ):
            raise ConnectorDegraded("Défi anti-bot")
    return body


def utc_date(value: str) -> datetime:
    date = datetime.fromisoformat(value)
    if date.tzinfo is None:
        raise ValueError
    return date.astimezone(UTC)


class Connector(ABC):
    slug: str
    name: str
    capabilities: frozenset[str] = frozenset({"discover_public"})

    def __init__(
        self,
        fetch: Callable[[str], bytes] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.fetch = fetch or fetch_public
        self.sleep = sleep

    def read(self, url: str, *, retry: bool = True) -> bytes:
        for attempt in range(2):
            try:
                return check_response(self.fetch(url))
            except HTTPError as exc:
                with exc:
                    if exc.code in (403, 429):
                        raise ConnectorDegraded(f"HTTP {exc.code}") from None
                    if exc.fp is not None:
                        try:
                            check_response(exc.read(LIMIT + 1))
                        except (OSError, HTTPException):
                            raise ConnectorError("Réponse HTTP interrompue") from None
                    if not 500 <= exc.code < 600:
                        raise ConnectorError(f"HTTP {exc.code}") from None
            except (OSError, HTTPException):
                pass
            if attempt or not retry:
                break
            self.sleep(2.0)
        raise ConnectorError("Service indisponible")

    def read_json(self, url: str, *, retry: bool = True) -> dict:
        try:
            data = json.loads(self.read(url, retry=retry))
        except (ValueError, RecursionError):
            raise ConnectorError("JSON invalide") from None
        if not isinstance(data, dict):
            raise ConnectorError("Objet JSON attendu")
        return data

    @abstractmethod
    def discover(self) -> list[DiscoveredOffer]:
        """Découverte synchrone à exécuter dans un thread."""
