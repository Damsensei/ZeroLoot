"""Régressions entre deux envois du worker."""

import pytest
import test_notifications as support
from sqlalchemy import delete, update

from zeroloot import outbox
from zeroloot.discord import SendResult
from zeroloot.main import app
from zeroloot.tables import notification_channels, offers

config = support.config
connector = support.connector
sender = support.sender
client = support.client


@pytest.mark.parametrize(
    "result",
    [
        SendResult(False, 429, retry_after=10, rate_limit_wait=60),
        SendResult(True, 204, rate_limit_wait=60),
    ],
)
def test_limit_between_deliveries(client, sender, result):
    channel = support.create(client)
    path = f"{support.CHANNELS}/{channel['id']}/test"
    sender.results = [result]
    client.post(path, json={})
    support.set_clock(support.at(40))
    client.post(path, json={})
    assert len(sender.calls) == 1
    assert support.stored()[-1].next_attempt_at == support.at(60)
    support.set_clock(support.at(60))
    assert support.run(client, app.state.notifier.deliver) == (1 if result.ok else 2)


def test_deleted_channel_stops_reserved_batch(client, sender, monkeypatch):
    channel = support.create(client)
    with app.state.db.begin() as conn:
        for _ in range(2):
            outbox.queue_test(conn, channel["id"], support.T0)
    send = sender.send

    def remove_channel(url, payload):
        with app.state.db.begin() as conn:
            conn.execute(delete(notification_channels))
        return send(url, payload)

    monkeypatch.setattr(sender, "send", remove_channel)
    assert support.run(client, app.state.notifier.deliver) == 1
    assert len(sender.calls) == 1
    assert support.stored() == []


def test_reserved_reminder_changed(client, connector, sender, monkeypatch):
    connector.result = [support.offer("alpha", "jeu", ends_in_days=1)]
    support.scan(client, support.T0)
    channel = support.create(client)
    with app.state.db.begin() as conn:
        outbox.queue_test(conn, channel["id"], support.T0)
        assert outbox.queue_reminders(conn, support.T0) == 1
    send = sender.send

    def change_end(url, payload):
        with app.state.db.begin() as conn:
            conn.execute(update(offers).values(ends_at=support.at(3600)))
        return send(url, payload)

    monkeypatch.setattr(sender, "send", change_end)
    assert support.run(client, app.state.notifier.deliver) == 1
    reminder = support.stored()[-1]
    assert reminder.status == "failed" and reminder.attempts == 0
    assert reminder.error == outbox.ERRORS["ends_changed"]
