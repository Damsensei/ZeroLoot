import urllib.request

import pytest


@pytest.fixture(autouse=True)
def sandbox(monkeypatch):
    """Aucun scan planifié ni accès réseau pendant les tests."""
    monkeypatch.setenv("ZEROLOOT_SCAN_INTERVAL_HOURS", "0")
    monkeypatch.setenv("ZEROLOOT_NOTIFY_INTERVAL_SECONDS", "0")

    def forbidden(*args, **kwargs):
        pytest.fail("Accès réseau interdit")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden)
