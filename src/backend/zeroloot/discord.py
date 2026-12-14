import json
import math
import re
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo
from urllib.error import HTTPError, URLError

_WEBHOOK = re.compile(
    r"https://(?:discord|discordapp)\.com/api/webhooks/[0-9]{17,20}/[A-Za-z0-9_-]{20,100}/?"
)
_DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
_MONTHS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]
_REMINDERS = {
    "reminder_3d": "3 jours",
    "reminder_1d": "1 jour",
    "reminder_6h": "6 heures",
}


def validate_webhook_url(url: str) -> str:
    if not isinstance(url, str) or len(url) > 300 or not _WEBHOOK.fullmatch(url):
        raise ValueError("URL de webhook Discord invalide")
    return url.rstrip("/")


def mask_webhook_url(url: str) -> str:
    prefix, ident, _ = validate_webhook_url(url).rsplit("/", 2)
    return f"{prefix}/{ident[:4]}…/••••"


@dataclass(frozen=True)
class SendResult:
    ok: bool
    status: int | None
    retry_after: float | None = None
    rate_limit_wait: float | None = None
    permanent: bool = False
    error: str | None = None


MAX_WAIT = 24 * 3600.0


def _seconds(value) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        delay = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    # Plafonné : une valeur démesurée ferait déborder timedelta côté planificateur.
    return min(delay, MAX_WAIT) if math.isfinite(delay) and delay >= 0 else None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse toute redirection : l'URL du webhook (jeton compris) ne quitte pas Discord
    et un 3xx n'est jamais pris pour un envoi réussi."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _result(response) -> SendResult:
    status = response.status
    headers = {key.lower(): value for key, value in (response.headers or {}).items()}
    wait = None
    if headers.get("x-ratelimit-remaining") == "0":
        wait = _seconds(headers.get("x-ratelimit-reset-after"))
    if 200 <= status < 300:
        return SendResult(True, status, rate_limit_wait=wait)
    retry = _seconds(headers.get("retry-after"))
    if status == 429:
        try:
            body = json.loads(response.read(65536))
            if isinstance(body, dict):
                delay = _seconds(body.get("retry_after"))
                if delay is not None:
                    retry = delay
        except (ValueError, OSError, RecursionError):
            pass
        if retry is None:
            retry = _seconds(headers.get("x-ratelimit-reset-after"))
        error = "Limite de débit Discord (429)"
    elif 300 <= status < 400:
        error = f"Redirection refusée ({status})"
    else:
        error = f"Discord a refusé le webhook ({status})"
    return SendResult(False, status, retry, wait, status in (400, 401, 403, 404), error)


class DiscordSender:
    def __init__(self, timeout: float = 10.0, opener=None):
        self.timeout = timeout
        self.opener = opener

    def send(self, url: str, payload: dict) -> SendResult:
        try:
            url = validate_webhook_url(url)
        except ValueError:
            return SendResult(
                False, None, permanent=True, error="URL de webhook Discord invalide"
            )
        try:
            data = json.dumps(payload, allow_nan=False).encode()
            request = urllib.request.Request(
                url,
                data=data,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "ZeroLoot (self-hosted)",
                },
            )
            opener = self.opener or _OPENER.open
            try:
                response = opener(request, timeout=self.timeout)
            except HTTPError as exc:
                response = exc
            with response:
                return _result(response)
        except TimeoutError:
            return SendResult(False, None, error="Délai dépassé")
        except URLError as exc:
            error = (
                "Délai dépassé"
                if isinstance(exc.reason, TimeoutError)
                else "Erreur réseau"
            )
            return SendResult(False, None, error=error)
        except Exception:  # noqa: BLE001
            # Ne jamais propager les détails du transport, qui peuvent inclure le jeton.
            return SendResult(False, None, error="Erreur d’envoi Discord")


def _safe(text: str) -> str:
    return text.replace("@", "@\u200b").replace("<#", "<\u200b#")


def _deadline(value: datetime | str | None, tz: tzinfo) -> str:
    if not value:
        return "Date de fin inconnue"
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        # SQLite restitue des dates naïves : elles sont stockées en UTC.
        value = value.replace(tzinfo=UTC)
    local = value.astimezone(tz)
    return (
        f"Se termine le {_DAYS[local.weekday()]} {local.day} {_MONTHS[local.month - 1]} "
        f"{local:%Y à %H:%M} <t:{int(local.timestamp())}:R>"
    )


def offer_embed(offer: dict, *, tz: tzinfo) -> dict:
    label = {"game": "Jeu", "dlc": "DLC"}.get(offer["kind"], "Autre")
    platform = _safe(offer["platform"])[:3900]
    embed = {
        "title": _safe(offer["title"])[:256],
        "description": f"**{platform}** · {label}\n{_deadline(offer.get('ends_at'), tz)}",
        "color": 0x5865F2,
    }
    # Une URL refusée par Discord (400) bloquerait tout le message : on l'omet.
    if _link(offer.get("url")):
        embed["url"] = offer["url"]
    if _link(offer.get("image_url")):
        embed["image"] = {"url": offer["image_url"]}
    return embed


_LINK = re.compile(r"https?://[^\s<>\"]+", re.ASCII)


def _link(value) -> bool:
    return (
        isinstance(value, str) and len(value) <= 2048 and bool(_LINK.fullmatch(value))
    )


def _heading(kind: str, count: int, ends_hint: str | None) -> str:
    if kind == "new_offer":
        return (
            "Nouvelle offre gratuite"
            if count == 1
            else f"{count} nouvelles offres gratuites"
        )
    if kind in _REMINDERS:
        return f"Rappel : se termine dans {_safe(ends_hint or _REMINDERS[kind])}"
    if kind == "weekly_summary":
        return (
            f"Résumé hebdomadaire : {count} offre{'s' if count != 1 else ''} en cours"
        )
    if kind == "current_offers":
        return "Offres gratuites en cours"
    if kind == "test":
        return "Test ZeroLoot : ce canal fonctionne"
    raise ValueError("Type de notification inconnu")


def build_payloads(
    kind: str, offers: list[dict], *, tz: tzinfo, ends_hint: str | None = None
) -> list[dict]:
    content = _heading(kind, len(offers), ends_hint)[:2000]
    if kind == "test" or not offers:
        if kind in ("weekly_summary", "current_offers"):
            content = "Aucune offre gratuite en cours"
        elif kind != "test":
            return []
        return [{"content": content, "allowed_mentions": {"parse": []}}]

    messages = []
    batch = []
    size = 0
    for offer in offers:
        embed = offer_embed(offer, tz=tz)
        length = len(embed["title"]) + len(embed["description"])
        if not batch or len(batch) == 10 or size + length > 6000:
            batch = []
            size = 0
            messages.append(
                {"content": content, "allowed_mentions": {"parse": []}, "embeds": batch}
            )
        batch.append(embed)
        size += length
    return messages
