import json
import secrets
import urllib.request
from datetime import UTC, datetime, timedelta, timezone
from email.message import Message
from io import BytesIO
from unittest.mock import Mock
from urllib.error import HTTPError, URLError
from urllib.response import addinfourl

import pytest

from zeroloot import discord
from zeroloot.discord import (
    DiscordSender,
    build_payloads,
    mask_webhook_url,
    offer_embed,
    validate_webhook_url,
)


@pytest.fixture
def url():
    return f"https://discord.com/api/webhooks/{10**17 + secrets.randbelow(10**17)}/{secrets.token_urlsafe(40)}"


def test_urls(url):
    prefix, ident, token = url.rsplit("/", 2)
    for valid in [url, url.replace("discord.com", "discordapp.com")]:
        assert validate_webhook_url(valid + "/") == valid
        assert validate_webhook_url(valid) == valid
        assert (
            mask_webhook_url(valid) == valid.rsplit("/", 2)[0] + f"/{ident[:4]}…/••••"
        )
    opener = Mock()
    bad = [
        url.replace("https", "http"),
        url + "?x",
        url + "#",
        url + "/extra",
        url + "\n",
        url + " ",
        prefix + "/" + ident + "/" + token[:19],
        url.replace(ident, ident[:16]),
        url.replace(token, token * 2),
    ]
    for host in [
        "example.org",
        "discord.com.evil.tld",
        "discord.com:443",
        "user@discord.com",
    ]:
        bad.append(url.replace("discord.com", host))
    for value in bad:
        with pytest.raises(ValueError, match="^URL de webhook Discord invalide$"):
            validate_webhook_url(value)
        result = DiscordSender(opener=opener).send(value, {})
        assert result.permanent and not result.ok and token not in repr(result)
    opener.assert_not_called()


@pytest.mark.parametrize("status", [200, 204])
def test_send(url, status):
    response = BytesIO()
    response.status = status
    response.headers = {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset-After": "1.75"}
    opener = Mock(return_value=response)
    payload = {"content": "été"}
    result = DiscordSender(opener=opener).send(url, payload)
    assert result.ok and result.status == status and result.rate_limit_wait == 1.75
    request = opener.call_args.args[0]
    assert request.full_url == url and request.get_method() == "POST"
    assert request.get_header("Content-type") == "application/json"
    assert request.get_header("User-agent") == "ZeroLoot (self-hosted)"
    assert (
        json.loads(request.data) == payload and opener.call_args.kwargs["timeout"] == 10
    )


@pytest.mark.parametrize(
    "status,body,retry",
    [
        (429, b'{"retry_after":2.5}', 2.5),
        (429, b"invalid", 4),
        (429, b'{"retry_after":-1}', 4),
        (400, b"", None),
        (401, b"", None),
        (403, b"", None),
        (404, b"", None),
        (500, b"", None),
    ],
)
def test_http_error(url, status, body, retry, caplog):
    headers = {"Retry-After": "4"} if status == 429 else {}
    error = HTTPError(url, status, url, headers, BytesIO(body))
    result = DiscordSender(opener=Mock(side_effect=error)).send(url, {})
    assert not result.ok and result.status == status and result.retry_after == retry
    assert result.permanent == (status in (400, 401, 403, 404))
    assert 0 < len(result.error) <= 200
    assert url.split("/")[-1] not in repr(result) + caplog.text


@pytest.mark.parametrize("failure", [TimeoutError, URLError, OSError, RuntimeError])
def test_failure(url, failure, caplog):
    result = DiscordSender(opener=Mock(side_effect=failure(url))).send(url, {})
    assert not result.ok and not result.permanent and result.status is None
    assert result.error and url.split("/")[-1] not in repr(result) + caplog.text


@pytest.fixture
def offer():
    return {
        "title": "Jeu @everyone <@123>",
        "platform": "Boutique @here",
        "kind": "game",
        "url": "https://example.org/" + secrets.token_urlsafe(),
        "image_url": None,
        "ends_at": datetime(2026, 12, 15, 16, tzinfo=UTC),
    }


def test_embed(offer):
    tz = timezone(timedelta(hours=1))
    embed = offer_embed(offer, tz=tz)
    assert embed["url"] == offer["url"] and "image" not in embed
    assert "@everyone" not in embed["title"] and "<@123>" not in embed["title"]
    assert "@here" not in embed["description"] and "Jeu" in embed["description"]
    assert "mardi 15 décembre 2026 à 17:00" in embed["description"]
    assert f"<t:{int(offer['ends_at'].timestamp())}:R>" in embed["description"]
    offer["ends_at"] = offer["ends_at"].isoformat()
    assert offer_embed(offer, tz=tz) == embed
    offer.update(ends_at=None, kind="dlc", title="x" * 300, image_url=offer["url"])
    embed = offer_embed(offer, tz=tz)
    assert len(embed["title"]) == 256 and embed["image"]["url"] == offer["url"]
    assert (
        "DLC" in embed["description"] and "Date de fin inconnue" in embed["description"]
    )


@pytest.mark.parametrize("long", [True, False])
def test_batches(offer, long):
    if long:
        offer["platform"] = "x" * 1100
    messages = build_payloads("new_offer", [offer] * 25, tz=UTC)
    assert len(messages) > 3 if long else len(messages) == 3
    assert sum(len(m["embeds"]) for m in messages) == 25
    for message in messages:
        assert len(message["embeds"]) <= 10
        assert (
            sum(len(e["title"]) + len(e["description"]) for e in message["embeds"])
            <= 6000
        )
        assert message["allowed_mentions"] == {"parse": []}
        assert message["content"] == "25 nouvelles offres gratuites"


def test_headings(offer):
    for kind in ["weekly_summary", "current_offers", "test"]:
        (message,) = build_payloads(kind, [], tz=UTC)
        assert not message.get("embeds") and message["allowed_mentions"] == {
            "parse": []
        }
        assert message["content"] == (
            "Test ZeroLoot : ce canal fonctionne"
            if kind == "test"
            else "Aucune offre gratuite en cours"
        )
    for kind, label in [
        ("reminder_3d", "3 jours"),
        ("reminder_1d", "1 jour"),
        ("reminder_6h", "6 heures"),
        ("weekly_summary", "1 offre en cours"),
        ("current_offers", "Offres gratuites en cours"),
        ("new_offer", "Nouvelle offre gratuite"),
    ]:
        (message,) = build_payloads(kind, [offer], tz=UTC)
        assert label in message["content"]


class _FakeHTTPS(urllib.request.HTTPSHandler):
    """Faux transport : répond 302 vers un autre hôte, sans réseau."""

    def __init__(self):
        super().__init__()
        self.calls = []

    def https_open(self, req):
        self.calls.append(req.full_url)
        headers = Message()
        headers["Location"] = "https://evil.example/steal"
        response = addinfourl(BytesIO(b""), headers, req.full_url, 302)
        response.msg = "Found"
        return response


def test_redirect_not_followed(url, monkeypatch, caplog):
    assert any(isinstance(h, discord._NoRedirect) for h in discord._OPENER.handlers)
    fake = _FakeHTTPS()
    opener = urllib.request.build_opener(discord._NoRedirect, fake)
    monkeypatch.setattr(discord, "_OPENER", opener)
    result = DiscordSender().send(url, {"content": "x"})
    assert fake.calls == [url]
    assert not result.ok and result.status == 302 and not result.permanent
    assert url.split("/")[-1] not in repr(result) + caplog.text


@pytest.mark.parametrize(
    "body,headers,retry",
    [
        (b"", {"X-RateLimit-Reset-After": "1.5"}, 1.5),
        (b'{"retry_after":1e300}', {}, discord.MAX_WAIT),
        (b"", {"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"}, None),
    ],
)
def test_rate_limit_fallbacks(url, body, headers, retry):
    error = HTTPError(url, 429, "Too Many Requests", headers, BytesIO(body))
    result = DiscordSender(opener=Mock(side_effect=error)).send(url, {})
    assert result.status == 429 and result.retry_after == retry


def test_embed_links_and_naive_dates(offer):
    offer["ends_at"] = datetime(2026, 12, 15, 16)
    embed = offer_embed(offer, tz=timezone(timedelta(hours=1)))
    assert "à 17:00" in embed["description"]
    for bad in ["javascript:alert(1)", "/relative", "https://x y", "x" * 3000, None]:
        offer.update(url=bad, image_url=bad)
        embed = offer_embed(offer, tz=UTC)
        assert "url" not in embed and "image" not in embed
