import itertools
import json
import secrets
import socket
import urllib.request
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import pytest

from zeroloot import steam_api
from zeroloot.steam_api import (
    ENDPOINT,
    SteamApiClient,
    mask_api_key,
    parse_steam_id,
    validate_api_key,
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Appel réseau interdit")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def test_offline_guard():
    # Le client par défaut (opener=None) passe par http.client → socket.create_connection.
    with pytest.raises(pytest.fail.Exception):
        socket.create_connection(("api.steampowered.com", 443))
    with pytest.raises(pytest.fail.Exception):
        socket.getaddrinfo("api.steampowered.com", 443)


@pytest.fixture
def steam_id():
    return "7656119" + f"{secrets.randbelow(10**10):010d}"


@pytest.fixture
def key():
    return secrets.token_hex(16)


@pytest.fixture
def check(key, steam_id, caplog):
    caplog.set_level("DEBUG")

    def run(opener, status):
        client = SteamApiClient(timeout=3.5, opener=opener)
        result = client.get_owned_games(key, steam_id)
        for value in (key, steam_id):
            assert value not in result.message
            assert value not in caplog.text
            assert value not in repr(client)
        assert result.status == status
        if status != "ok":
            assert result.appids == frozenset()
        return result

    return run


class Response(BytesIO):
    status = 200

    def __init__(self, body, url=ENDPOINT):
        super().__init__(body)
        self.url = url

    def geturl(self):
        return self.url


def test_parse_steam_id(steam_id):
    profile = f"https://steamcommunity.com/profiles/{steam_id}"
    for value in (steam_id, profile, profile + "/"):
        assert parse_steam_id(f" {value} ") == steam_id
    for value in (
        steam_id[:-1],
        steam_id + "0",
        "0" + steam_id[1:],
        steam_id[:-1] + "a",
        steam_id + "/",
        "https://steamcommunity.com/id/name",
        profile.replace("https:", "http:"),
        profile.replace(".com", ".com.example"),
        profile + "?",
        profile + "#fragment",
        profile + "/games",
        profile + "//",
        profile.replace("steamcommunity.com", "steamcommunity.com:443"),
        profile.replace("steamcommunity.com", "user@steamcommunity.com"),
        profile.replace("steamcommunity.com", "steamcommunity.com@evil.example"),
        profile.replace("steamcommunity.com", "www.steamcommunity.com"),
        profile.replace("steamcommunity.com", "steamcommunity.com.evil"),
        profile.replace("steamcommunity.com", "steamcommunity․com"),
        f"https://evil.example/?u=https://steamcommunity.com/profiles/{steam_id}",
        steam_id[:8] + " " + steam_id[8:],
        # Chiffres non ASCII : str.isdigit() les accepterait.
        steam_id[:-1] + "١",
        steam_id.translate({ord(c): ord(c) + 0xFEE0 for c in "0123456789"}),
        "",
        None,
        int(steam_id),
    ):
        with pytest.raises(ValueError, match="^SteamID64 invalide$"):
            parse_steam_id(value)


def test_api_key(key):
    assert validate_api_key(f" {key.upper()} ") == key.upper()
    fullwidth = key.translate({ord(c): ord(c) + 0xFEE0 for c in "0123456789abcdef"})
    for value in (key[:-1], key + "0", "z" + key[1:], fullwidth, "", None, b"0" * 32):
        with pytest.raises(ValueError, match="^Clé Web API invalide$"):
            validate_api_key(value)


def test_mask_api_key(key):
    assert mask_api_key(key) == "••••" + key[-4:]
    assert mask_api_key(f" {key} ") == "••••" + key[-4:]
    # Une valeur courte ne doit jamais être révélée, même partiellement.
    for value in ("", "a", "abcd", "abcdefgh", key[:15], None, 1234):
        assert mask_api_key(value) == "••••"


@pytest.mark.parametrize(
    ("api_key", "steamid", "status", "message"),
    [
        ("bad", None, "invalid_key", "Clé Web API invalide"),
        (None, "bad", "error", "SteamID64 invalide"),
        (None, "https://steamcommunity.com/id/name", "error", "SteamID64 invalide"),
    ],
)
def test_malformed_credentials(key, steam_id, api_key, steamid, status, message):
    def opener(*args, **kwargs):
        pytest.fail("Aucun appel attendu avec des identifiants mal formés")

    client = SteamApiClient(opener=opener)
    result = client.get_owned_games(api_key or key, steamid or steam_id)
    assert (result.status, result.message, result.appids) == (
        status,
        message,
        frozenset(),
    )


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf"), None, True])
def test_invalid_timeout(timeout):
    with pytest.raises(ValueError):
        SteamApiClient(timeout=timeout)


def test_get_owned_games(check, key, steam_id):
    requests = []

    def opener(request, timeout):
        requests.append((request, timeout))
        games = [{"appid": x} for x in (11, 42, 42, True, 0, -1, "7", None)]
        return Response(json.dumps({"response": {"games": games}}).encode())

    result = check(opener, "ok")
    assert result.appids == frozenset({11, 42})
    ((request, timeout),) = requests
    assert timeout == 3.5
    assert request.get_method() == "GET"
    assert request.data is None
    url = urlsplit(request.full_url)
    assert url._replace(query="").geturl() == ENDPOINT
    assert parse_qs(url.query, keep_blank_values=True) == {
        "key": [key],
        "steamid": [steam_id],
        "include_appinfo": ["0"],
        "include_played_free_games": ["1"],
    }


@pytest.mark.parametrize(
    "response",
    [{}, {"game_count": 1}, {"games": []}, {"game_count": 0, "games": [{"appid": 1}]}],
)
def test_private(check, response):
    result = check(
        lambda *a, **kw: Response(json.dumps({"response": response}).encode()),
        "private",
    )
    assert result.message == "Bibliothèque privée ou vide : possession inconnue"


@pytest.mark.parametrize("code", [401, 403, 429, 500, 302])
def test_http_error(check, code):
    def opener(request, timeout):
        url = request.full_url
        raise HTTPError(url, code, url, {}, BytesIO(url.encode()))

    rejected = code in (401, 403)
    result = check(opener, "invalid_key" if rejected else "error")
    if rejected:
        assert result.message == "Clé Web API refusée par Steam"
    if code == 429:
        assert result.message == "Limite de requêtes Steam atteinte"


@pytest.mark.parametrize(
    "error", [TimeoutError, URLError, OSError, ValueError, RuntimeError]
)
def test_transport_error(check, error):
    def opener(request, timeout):
        try:
            raise HTTPError(request.full_url, 500, request.full_url, {}, None)
        except HTTPError as cause:
            raise error(request.full_url) from cause

    # Aucune exception (ni sa cause chaînée, qui porte l'URL avec la clé) ne remonte.
    check(opener, "error")


@pytest.mark.parametrize(
    "body",
    [b"", b"[]", b"{}", b'{"response":{"games":{}}}', b'{"response":{"games":[{}]}}'],
)
def test_invalid_response(check, body):
    check(lambda *a, **kw: Response(body), "error")


def test_invalid_json(check, key, steam_id):
    check(lambda *a, **kw: Response(f"{key} {steam_id}".encode()), "error")


@pytest.mark.parametrize(
    "url", ["http://api.steampowered.com", "https://api.steampowered.com.example"]
)
def test_final_url(check, url):
    check(lambda *a, **kw: Response(b'{"response":{}}', url), "error")


def test_redirect(check, monkeypatch):
    calls = []

    def redirect(self, request):
        calls.append(request)
        response = Response(b"", request.full_url)
        response.code = response.status = 302
        response.msg = "Found"
        response.headers = {"location": "https://example.invalid/"}
        response.info = lambda: response.headers
        return response

    monkeypatch.setattr(urllib.request.HTTPSHandler, "https_open", redirect)
    check(None, "error")
    assert len(calls) == 1


def test_size_limit(check):
    limit = 8 * 1024 * 1024
    response = Response(b'{"response":{}}' + b" " * (2 * limit))
    sizes = []

    def read(size=-1):
        assert 0 < size <= 64 * 1024
        sizes.append(size)
        return BytesIO.read(response, size)

    response.read = read
    check(lambda *a, **kw: response, "error")
    assert sum(sizes) == limit + 1


def test_large_valid_body_under_limit(check):
    games = [{"appid": n} for n in range(1, 50_001)]
    body = json.dumps({"response": {"game_count": 50_000, "games": games}}).encode()
    assert 64 * 1024 < len(body) < 8 * 1024 * 1024
    result = check(lambda *a, **kw: Response(body), "ok")
    assert len(result.appids) == 50_000


@pytest.mark.parametrize(("step", "status"), [(0, "ok"), (1, "error")])
def test_total_deadline(check, monkeypatch, step, status):
    # Serveur au compte-gouttes (un octet par lecture) : chaque lecture respecte le
    # timeout du socket, mais la durée totale (3 × 3,5 s ici) doit rester bornée.
    clock = itertools.count(0, step)
    monkeypatch.setattr(steam_api.time, "monotonic", lambda: next(clock))

    class Drip(Response):
        def read(self, size=-1):
            return BytesIO.read(self, 1)

    check(lambda *a, **kw: Drip(b'{"response":{"games":[{"appid":7}]}}'), status)
