"""Régressions de la revue croisée. Réutilise les fixtures hors ligne."""

import secrets

import test_notifications as support

config = support.config
connector = support.connector
sender = support.sender
client = support.client


def test_webhook_as_channel_name(client):
    url, _ = support.webhook()
    short = url.rsplit("/", 1)[0] + "/" + secrets.token_urlsafe(18)
    path = support.CHANNELS
    result = client.post(path, json={"name": short, "webhook_url": short})
    assert result.status_code == 422 and short not in result.text
    channel = support.create(client)
    result = client.put(f"{path}/{channel['id']}", json={"name": short})
    assert result.status_code == 422 and short not in result.text
    assert short not in client.get(path).text


def test_sqlite_integer_bounds(client):
    large = 2**63
    path = f"{support.CHANNELS}/{large}"
    assert client.put(path, json={}).status_code == 422
    for params in ({"channel_id": large}, {"page": large}):
        assert client.get(support.HISTORY, params=params).status_code == 422
