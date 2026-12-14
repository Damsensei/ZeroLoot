import json
import math
import re
import time
import urllib.request
from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit

ENDPOINT = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"
_MAX_BYTES = 8 * 1024 * 1024
_CHUNK = 64 * 1024
_TOTAL_FACTOR = 3  # durée totale maximale = 3 × timeout
_PROFILE = re.compile(r"https://steamcommunity\.com/profiles/(7656119[0-9]{10})/?")


def parse_steam_id(value: str) -> str:
    if isinstance(value, str):
        value = value.strip()
        if re.fullmatch(r"7656119[0-9]{10}", value):
            return value
        if match := _PROFILE.fullmatch(value):
            return match[1]
    raise ValueError("SteamID64 invalide")


def validate_api_key(key: str) -> str:
    if isinstance(key, str) and re.fullmatch(r"[a-fA-F0-9]{32}", key.strip()):
        return key.strip()
    raise ValueError("Clé Web API invalide")


def mask_api_key(key: str) -> str:
    # Au plus 4 caractères révélés, et aucun si la valeur est trop courte pour
    # que ces 4 caractères n'en soient qu'une petite partie.
    if not isinstance(key, str) or len(key.strip()) < 16:
        return "••••"
    return "••••" + key.strip()[-4:]


@dataclass(frozen=True)
class OwnedGamesResult:
    status: str
    appids: frozenset[int]
    message: str


_INVALID = OwnedGamesResult("error", frozenset(), "Réponse Steam invalide")
_UNAVAILABLE = OwnedGamesResult("error", frozenset(), "Steam injoignable")
_PRIVATE = OwnedGamesResult(
    "private", frozenset(), "Bibliothèque privée ou vide : possession inconnue"
)
_MALFORMED_KEY = OwnedGamesResult("invalid_key", frozenset(), "Clé Web API invalide")
_MALFORMED_ID = OwnedGamesResult("error", frozenset(), "SteamID64 invalide")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _decode(body: bytes) -> OwnedGamesResult:
    if len(body) > _MAX_BYTES:
        return _INVALID
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        return _INVALID
    if not isinstance(payload, dict) or not isinstance(payload.get("response"), dict):
        return _INVALID
    response = payload["response"]
    count = response.get("game_count")
    if "game_count" in response and (type(count) is not int or count < 0):
        return _INVALID
    games = response.get("games")
    if count == 0 or games is None or games == []:
        return _PRIVATE
    if not isinstance(games, list):
        return _INVALID
    appids = frozenset(
        game["appid"]
        for game in games
        if isinstance(game, dict)
        and type(game.get("appid")) is int
        and game["appid"] > 0
    )
    if not appids:
        return _INVALID
    return OwnedGamesResult("ok", appids, "Bibliothèque Steam consultée")


def _result(response, deadline: float) -> OwnedGamesResult:
    if response.status in (401, 403):
        return OwnedGamesResult(
            "invalid_key", frozenset(), "Clé Web API refusée par Steam"
        )
    if response.status == 429:
        return OwnedGamesResult(
            "error", frozenset(), "Limite de requêtes Steam atteinte"
        )
    if response.status != 200:
        return _UNAVAILABLE
    url = urlsplit(response.geturl())
    if url.scheme != "https" or url.netloc != "api.steampowered.com":
        return _INVALID
    return _decode(_read_capped(response, deadline))


def _read_capped(response, deadline: float) -> bytes:
    # Lecture par blocs : plafond de taille et durée totale bornée (le timeout
    # du socket ne borne que chaque lecture, pas un serveur qui envoie au compte-gouttes).
    chunks = []
    size = 0
    while size <= _MAX_BYTES:
        if time.monotonic() > deadline:
            raise TimeoutError
        chunk = response.read(min(_CHUNK, _MAX_BYTES + 1 - size))
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
    return b"".join(chunks)


class SteamApiClient:
    def __init__(self, timeout: float = 10.0, opener=None):
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, int | float)
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("Délai d'attente invalide")
        self.timeout = timeout
        self.opener = opener

    def get_owned_games(self, api_key: str, steam_id: str) -> OwnedGamesResult:
        # Identifiants mal formés : aucun appel réseau, message distinct de « injoignable ».
        try:
            key = validate_api_key(api_key)
        except ValueError:
            return _MALFORMED_KEY
        try:
            steamid = parse_steam_id(steam_id)
        except ValueError:
            return _MALFORMED_ID
        try:
            deadline = time.monotonic() + self.timeout * _TOTAL_FACTOR
            query = urlencode(
                {
                    "key": key,
                    "steamid": steamid,
                    "include_appinfo": 0,
                    "include_played_free_games": 1,
                }
            )
            request = urllib.request.Request(f"{ENDPOINT}?{query}", method="GET")
            opener = self.opener or _OPENER.open
            try:
                response = opener(request, timeout=self.timeout)
            except HTTPError as exc:
                response = exc
            with response:
                return _result(response, deadline)
        except Exception:  # noqa: BLE001
            # L'URL complète, clé comprise, peut figurer dans l'exception.
            return _UNAVAILABLE
