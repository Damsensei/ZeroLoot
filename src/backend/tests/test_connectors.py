import json
import urllib.request
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

from zeroloot.connectors import (
    ConnectorDegraded,
    ConnectorError,
    all_connectors,
    epic,
    gog,
    itch,
    steam,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Accès réseau interdit")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden)


def fixtures(paths):
    return lambda url: (FIXTURES / paths[url]).read_bytes()


def test_registry():
    connectors = all_connectors()
    assert [(c.slug, c.name) for c in connectors] == [
        ("epic", "Epic Games Store"),
        ("steam", "Steam"),
        ("gog", "GOG"),
        ("itch", "itch.io"),
    ]
    for c, fresh in zip(connectors, all_connectors(), strict=True):
        assert c is not fresh
        assert c.capabilities == {"discover_public"}


def test_epic():
    fetch = fixtures({epic.URL: "epic/promotions.json"})
    game, future, dlc, missing = epic.EpicConnector(fetch, Mock()).discover()
    assert game.title == "Cloud Vale"
    assert game.url.endswith("/p/cloud-vale")
    assert game.image_url.endswith("/0.jpg")
    assert game.ends_at == datetime(2026, 12, 17, 16, tzinfo=UTC)
    assert future.starts_at == datetime(2030, 12, 10, 16, tzinfo=UTC)
    assert future.url.endswith("/p/tomorrow")
    assert dlc.kind == "dlc" and dlc.url.endswith("/p/soundtrack")
    assert missing.url.endswith("/browse?q=No%20Map")


def test_steam():
    sleep = Mock()
    fetch = fixtures(
        {
            steam.SEARCH + "&category1=998": "steam/games.json",
            steam.SEARCH + "&category1=21": "steam/dlc.json",
            **{steam.DETAILS.format(i): f"steam/{i}.json" for i in range(101, 106)},
        }
    )
    game, dlc = steam.SteamConnector(fetch, sleep).discover()
    assert game.external_id == "101" and game.ends_at is None
    assert game.url == "https://store.steampowered.com/app/101/"
    assert dlc.kind == "dlc" and dlc.external_id == "105"
    assert sleep.call_count == 4


def test_steam_limit():
    details = []
    pauses = []

    def fetch(url):
        if url.startswith(steam.SEARCH):
            return json.dumps(
                {"items": [{"id": i, "name": "Game"} for i in range(1, 40)]}
            ).encode()
        details.append(url)
        return json.dumps({str(len(details)): {"success": False}}).encode()

    assert steam.SteamConnector(fetch, pauses.append).discover() == []
    assert len(details) == 25 and pauses == [1.5] * 24


def test_gog():
    fetch = fixtures({gog.URL: "gog/home.html"})
    (offer,) = gog.GogConnector(fetch, Mock()).discover()
    assert offer.title == "Water World" and offer.external_id == "water_world"
    assert offer.url == "https://www.gog.com/en/game/water_world"
    assert offer.image_url == "https://images.gog-statics.com/water.jpg"
    assert offer.ends_at == datetime(2026, 12, 17, 16, tzinfo=UTC)
    empty = fixtures({gog.URL: "gog/empty.html"})
    assert gog.GogConnector(empty, Mock()).discover() == []


def test_no_counter():
    def fetch(url):
        return b'<giveaway-banner><a href="/game/free">Free</a></giveaway-banner>'

    assert gog.GogConnector(fetch, Mock()).discover()[0].ends_at is None


@pytest.mark.parametrize("code", [403, 429, 503])
def test_degraded(code):
    sleep = Mock()
    body = BytesIO((FIXTURES / "challenge.html").read_bytes() if code == 503 else b"")
    fetch = Mock(side_effect=HTTPError(gog.URL, code, "", {}, body))
    with pytest.raises(ConnectorDegraded):
        gog.GogConnector(fetch, sleep).discover()
    sleep.assert_not_called()


@pytest.mark.parametrize(
    "cls",
    [epic.EpicConnector, steam.SteamConnector, gog.GogConnector, itch.ItchConnector],
)
def test_invalid_and_challenge(cls):
    with pytest.raises(ConnectorDegraded):
        cls(lambda url: (FIXTURES / "challenge.html").read_bytes(), Mock()).discover()
    with pytest.raises(ConnectorError) as error:
        cls(lambda url: b"invalid", Mock()).discover()
    assert type(error.value) is ConnectorError


def test_default_request(monkeypatch):
    open_url = Mock(side_effect=[TimeoutError(), BytesIO(b"<html></html>")])
    monkeypatch.setattr(urllib.request, "urlopen", open_url)
    sleep = Mock()
    assert gog.GogConnector(sleep=sleep).discover() == []
    sleep.assert_called_once_with(2.0)
    (request,) = open_url.call_args.args
    assert request.get_header("User-agent") == "ZeroLoot/0.1.0 (+self-hosted)"
    assert open_url.call_args.kwargs["timeout"] == 15


def test_epic_mystery_game_links_to_free_games_page():
    # Réponse réelle d'Epic (13/12/2026) : productSlug vaut la chaîne "[]"
    # pour un jeu mystère non révélé, ce qui donnait une page 404.
    fetch = fixtures({epic.URL: "epic/mystery.json"})
    offers = {o.title: o for o in epic.EpicConnector(fetch, Mock()).discover()}
    mystery = offers["Mystery Game 2 - Holiday Sale 2026"]
    assert mystery.url == f"{epic.STORE}/free-games"
    assert "%5B" not in mystery.url
    revealed = offers["Skull and Bones Deluxe Edition"]
    assert revealed.url == f"{epic.STORE}/p/skull-and-bones--deluxe-edition"


@pytest.mark.parametrize("value", [None, "", "[]", " [] ", "{}", "a b", 3])
def test_epic_rejects_invalid_slugs(value):
    assert epic.clean_slug(value) is None


def test_epic_slug_cleanup():
    assert epic.clean_slug("/my-game/home") == "my-game"


def test_steam_free_dlc_with_final_equal_initial():
    # Réponses réelles de Steam (14/12/2026) : remise de 100 %, « Free »
    # affiché, mais final reste égal au prix initial.
    search = {
        "items": [
            {
                "name": "Edge of Memories - Legacy Costume Pack",
                "logo": "https://shared.akamai.steamstatic.com/store_item_assets"
                "/steam/apps/3896600/x/capsule_sm_120.jpg",
            }
        ]
    }
    details = {
        "3896600": {
            "success": True,
            "data": {
                "price_overview": {
                    "currency": "EUR",
                    "initial": 299,
                    "final": 299,
                    "discount_percent": 100,
                    "final_formatted": "Free",
                }
            },
        }
    }

    def fetch(url):
        if url.startswith(steam.SEARCH):
            return json.dumps(search if url.endswith("=21") else {"items": []}).encode()
        return json.dumps(details).encode()

    (offer,) = steam.SteamConnector(fetch, Mock()).discover()
    assert offer.external_id == "3896600" and offer.kind == "dlc"


def test_steam_partial_discount_is_not_free():
    def fetch(url):
        if url.startswith(steam.SEARCH):
            return json.dumps({"items": [{"id": 7, "name": "Promo"}]}).encode()
        price = {"initial": 1000, "final": 200, "discount_percent": 80}
        return json.dumps(
            {"7": {"success": True, "data": {"price_overview": price}}}
        ).encode()

    assert steam.SteamConnector(fetch, Mock()).discover() == []


def test_gog_bem_giveaway_block():
    html = (
        b'<section class="giveaway"><a class="giveaway__link" '
        b'href="/fr/game/cool_game"><span class="giveaway__title">Cool Game</span>'
        b'<div class="giveaway__image"><img src="https://images.gog-statics.com/c.jpg">'
        b"</div></a></section>"
    )
    (offer,) = gog.GogConnector(lambda url: html, Mock()).discover()
    assert offer.external_id == "cool_game" and offer.title == "Cool Game"


def test_gog_styles_alone_are_not_a_giveaway():
    # La page actuelle embarque les styles .giveaway__image même sans cadeau.
    html = b"<html><style>.giveaway__image img{top:0}</style><body></body></html>"
    assert gog.GogConnector(lambda url: html, Mock()).discover() == []


def test_itch_keeps_only_full_discount_on_paid_games():
    # Extrait du flux réel itch.io du 14/12/2026 : 2 jeux à 100 %, 1 remise
    # partielle, 1 jeu à 0 %.
    fetch = fixtures({itch.URL: "itch/on-sale.xml"})
    offers = itch.ItchConnector(fetch, Mock()).discover()
    assert [o.title for o in offers] == ["Don't Fix Her Pipes", "Will Glow the Wisp"]
    first = offers[0]
    assert first.platform == "itch" and first.kind == "game"
    assert first.url == "https://deeplookgames.itch.io/dont-fix-her-pipes"
    assert first.external_id == "deeplookgames.itch.io/dont-fix-her-pipes"
    assert first.ends_at == datetime(2026, 12, 17, 5, 43, tzinfo=UTC)
    assert first.image_url.startswith("https://img.itch.zone/")


@pytest.mark.parametrize(
    "link",
    ["http://a.itch.io/x", "https://evil.example/x", "https://itch.io.evil.tld/x", ""],
)
def test_itch_rejects_non_official_links(link):
    feed = (
        "<rss><channel><item><plainTitle>X</plainTitle><discountpercent>100"
        f"</discountpercent><price>$0.00</price><fullPrice>$1.00</fullPrice><link>{link}"
        "</link></item></channel></rss>"
    ).encode()
    assert itch.ItchConnector(lambda url: feed, Mock()).discover() == []


def test_itch_free_forever_is_not_an_offer():
    feed = (
        b"<rss><channel><item><plainTitle>X</plainTitle><discountpercent>100"
        b"</discountpercent><price>$0.00</price><fullPrice>$0.00</fullPrice>"
        b"<link>https://a.itch.io/x</link></item></channel></rss>"
    )
    assert itch.ItchConnector(lambda url: feed, Mock()).discover() == []


def test_itch_invalid_feed():
    with pytest.raises(ConnectorError):
        itch.ItchConnector(lambda url: b"<html>", Mock()).discover()
