import json
import re
import urllib.request
from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit

ENDPOINT = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"
_MAX_BYTES = 8 * 1024 * 1024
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
    return "••••" + key[-4:]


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


def _result(response) -> OwnedGamesResult:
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
    return _decode(response.read(_MAX_BYTES + 1))


class SteamApiClient:
    def __init__(self, timeout: float = 10.0, opener=None):
        self.timeout = timeout
        self.opener = opener

    def get_owned_games(self, api_key: str, steam_id: str) -> OwnedGamesResult:
        try:
            query = urlencode(
                {
                    "key": validate_api_key(api_key),
                    "steamid": parse_steam_id(steam_id),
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
                return _result(response)
        except Exception:  # noqa: BLE001
            # L'URL complète, clé comprise, peut figurer dans l'exception.
            return _UNAVAILABLE
