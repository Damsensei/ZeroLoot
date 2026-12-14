"""Smoke test hors ligne de la phase 4 (notifications Discord).

Exécution, depuis la racine du dépôt :

    uv run --project src/backend python scripts/smoke_phase4.py

- Données et clé maîtresse dans un dossier temporaire supprimé à la fin.
- Planificateurs désactivés (ZEROLOOT_SCAN_INTERVAL_HOURS=0,
  ZEROLOOT_NOTIFY_INTERVAL_SECONDS=0) : le worker est appelé explicitement.
- Faux Discord : serveur HTTP local sur 127.0.0.1. Le vrai `DiscordSender`
  est utilisé (en-têtes, 429, corps JSON) ; seul son `opener` est remplacé pour
  rediriger la requête vers le serveur local. Toute ouverture d'URL hors de
  127.0.0.1 (urlopen et OpenerDirector.open) fait échouer le script.
- Connecteur factice en mémoire : aucun store contacté.
- Mot de passe, URL et jeton de webhook générés à l'exécution, jamais affichés.
"""

import base64
import io
import json
import logging
import os
import secrets
import sys
import tempfile
import threading
import urllib.request
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
API = "/api/v1"
NOTIF = API + "/notifications"
T0 = datetime(2026, 12, 14, 10, 0)  # UTC naïf, comme app.state.clock
sys.path.insert(0, str(ROOT / "src" / "backend"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# --- Garde réseau -------------------------------------------------------------

LOCAL_HOSTS = {"127.0.0.1"}
_original_open = urllib.request.OpenerDirector.open


def _host(target) -> str | None:
    url = target.full_url if isinstance(target, urllib.request.Request) else target
    return urlsplit(str(url)).hostname


def guarded_open(self, target, *args, **kwargs):
    if _host(target) not in LOCAL_HOSTS:
        raise AssertionError("Accès réseau interdit pendant le smoke test")
    return _original_open(self, target, *args, **kwargs)


def no_urlopen(*args, **kwargs):
    raise AssertionError("Accès réseau interdit pendant le smoke test")


urllib.request.OpenerDirector.open = guarded_open
urllib.request.urlopen = no_urlopen


def check(condition: bool, label: str) -> None:
    print(("OK   " if condition else "ECHEC") + " " + label)
    if not condition:
        raise SystemExit(1)


# --- Faux Discord (127.0.0.1) -------------------------------------------------


class FakeDiscord:
    def __init__(self):
        self.received: list[dict] = []
        self.paths: list[str] = []
        self.responses: list[tuple[int, dict, bytes]] = []
        self.lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length))
                with fake.lock:
                    fake.received.append(body)
                    fake.paths.append(self.path)
                    status, headers, payload = (
                        fake.responses.pop(0) if fake.responses else (204, {}, b"")
                    )
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                return None

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    def opener(self):
        """Opener du DiscordSender : même chemin, hôte remplacé par 127.0.0.1."""
        local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        base = f"http://127.0.0.1:{self.port}"

        def open_local(request, timeout=None):
            parts = urlsplit(request.full_url)
            if parts.hostname not in {"discord.com", "discordapp.com"}:
                check(False, "le sender vise un webhook Discord")
            redirected = urllib.request.Request(
                base + parts.path,
                data=request.data,
                method=request.get_method(),
                headers=dict(request.header_items()),
            )
            return local.open(redirected, timeout=timeout)

        return open_local

    def count(self) -> int:
        with self.lock:
            return len(self.received)


# --- Connecteur factice -------------------------------------------------------


def build_connector():
    from zeroloot.connectors import Connector, DiscoveredOffer

    class Fake(Connector):
        slug = "fakestore"
        name = "Fake Store"

        def __init__(self):
            super().__init__(fetch=self.forbidden, sleep=lambda s: None)
            self.offers: list[DiscoveredOffer] = []

        @staticmethod
        def forbidden(url):
            raise AssertionError("Accès réseau interdit")

        def discover(self):
            return list(self.offers)

    def offer(external_id: str, title: str) -> DiscoveredOffer:
        return DiscoveredOffer(
            platform="fakestore",
            external_id=external_id,
            title=title,
            kind="game",
            url=f"https://example.invalid/fakestore/{external_id}",
            starts_at=datetime(2026, 12, 1, tzinfo=UTC),
            ends_at=datetime(2026, 12, 24, tzinfo=UTC),
        )

    return Fake(), offer


def webhook() -> tuple[str, str]:
    token = secrets.token_urlsafe(48)
    ident = 10**17 + secrets.randbelow(9 * 10**17)
    return f"https://discord.com/api/webhooks/{ident}/{token}", token


# --- Scénario -----------------------------------------------------------------


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="zeroloot-smoke4-") as tmp:
        key = Path(tmp) / "master.key"
        key.write_bytes(base64.b64encode(os.urandom(32)))
        os.environ.update(
            ZEROLOOT_DATA_DIR=str(Path(tmp) / "data"),
            ZEROLOOT_SCAN_INTERVAL_HOURS="0",
            ZEROLOOT_NOTIFY_INTERVAL_SECONDS="0",
            ZEROLOOT_COOKIE_SECURE="false",
            ZEROLOOT_MASTER_KEY_FILE=str(key),
            TZ="UTC",
        )
        os.environ.pop("ZEROLOOT_STATIC_DIR", None)

        logs = io.StringIO()
        handler = logging.StreamHandler(logs)
        logging.getLogger().addHandler(handler)
        logging.getLogger().setLevel(logging.DEBUG)

        try:
            urllib.request.urlopen("https://discord.com/api/webhooks/1/x")
            guarded = False
        except AssertionError:
            guarded = True
        check(guarded, "garde réseau : urlopen vers l'extérieur échoue")

        from fastapi.testclient import TestClient
        from zeroloot import main as app_module
        from zeroloot.discord import DiscordSender

        fake_connector, offer = build_connector()
        app_module.all_connectors = lambda: [fake_connector]
        url, token = webhook()
        responses: list[str] = []

        def track(response):
            responses.append(response.text)
            return response

        with FakeDiscord() as discord, TestClient(app_module.app) as client:
            state = app_module.app.state
            clock = {"now": T0}
            state.clock = lambda: clock["now"]
            state.discord_sender = DiscordSender(timeout=5, opener=discord.opener())

            def scan() -> None:
                started = client.post(f"{API}/scans", json={})
                check(started.status_code == 202, "POST /scans = 202")
                for _ in range(500):
                    if not client.get(f"{API}/scans").json()["running"]:
                        return
                    threading.Event().wait(0.01)
                check(False, "le scan se termine")

            def deliver() -> int:
                return client.portal.call(state.notifier.deliver)

            password = secrets.token_urlsafe(24)
            setup = client.post(
                f"{API}/auth/setup", json={"username": "admin", "password": password}
            )
            check(setup.status_code == 200, "setup du compte admin = 200")

            # Offre A vue AVANT la création du canal.
            fake_connector.offers = [offer("a", "Jeu Ancien")]
            scan()

            clock["now"] = T0 + timedelta(minutes=1)
            created = track(
                client.post(
                    f"{NOTIF}/channels", json={"name": "Salon test", "webhook_url": url}
                )
            )
            check(created.status_code == 201, "création du canal = 201")
            channel = created.json()
            channel_id = channel["id"]
            check(
                "webhook_url" not in channel
                and channel["webhook_hint"].endswith("••••"),
                "réponse de création : pas d'URL, indice masqué",
            )
            listed = track(client.get(f"{NOTIF}/channels"))
            check(listed.status_code == 200 and len(listed.json()) == 1, "liste = 1")

            # Bouton Tester.
            before = discord.count()
            tested = track(client.post(f"{NOTIF}/channels/{channel_id}/test", json={}))
            check(tested.status_code == 202, "POST test = 202")
            check(
                discord.count() == before + 1
                and discord.received[-1]["content"].startswith("Test ZeroLoot"),
                "message de test reçu par le faux Discord",
            )
            check(
                discord.received[-1].get("allowed_mentions") == {"parse": []},
                "aucune mention autorisée dans le message",
            )

            # Offre B vue APRÈS la création du canal : seule annoncée.
            clock["now"] = T0 + timedelta(minutes=2)
            fake_connector.offers = [
                offer("a", "Jeu Ancien"),
                offer("b", "Jeu Nouveau"),
            ]
            before = discord.count()
            scan()
            new_messages = discord.received[before:]
            titles = [e["title"] for m in new_messages for e in m.get("embeds", [])]
            check(
                len(new_messages) == 1 and titles == ["Jeu Nouveau"],
                f"anti-inondation : seule l'offre nouvelle est annoncée ({titles})",
            )
            embed = new_messages[0]["embeds"][0]
            check(
                embed.get("url", "").startswith("https://")
                and "Fake Store" in embed["description"]
                and "Se termine le" in embed["description"],
                "embed lisible : lien officiel, plateforme, date de fin en français",
            )
            before = discord.count()
            scan()
            check(discord.count() == before, "nouveau scan : aucun doublon (dédup)")

            # Envoyer les offres en cours : un seul récapitulatif.
            before = discord.count()
            current = track(
                client.post(f"{NOTIF}/channels/{channel_id}/send-current", json={})
            )
            check(
                current.status_code == 202 and current.json()["offers"] == 2,
                "send-current = 202, 2 offres",
            )
            sent = discord.received[before:]
            check(
                len(sent) == 1
                and sorted(e["title"] for e in sent[0]["embeds"])
                == ["Jeu Ancien", "Jeu Nouveau"],
                "un seul message récapitulatif avec les 2 offres",
            )

            # 429 simulé puis succès.
            retry = json.dumps({"retry_after": 2.5, "global": False}).encode()
            discord.responses.append(
                (429, {"Content-Type": "application/json", "Retry-After": "3"}, retry)
            )
            before = discord.count()
            limited = client.post(f"{NOTIF}/channels/{channel_id}/test", json={})
            check(limited.status_code == 202, "second test = 202")
            check(
                discord.count() == before + 1, "tentative envoyée, Discord répond 429"
            )
            item = client.get(f"{NOTIF}/history").json()["items"][0]
            check(
                item["type"] == "test"
                and item["status"] == "pending"
                and item["attempts"] == 1
                and "429" in (item["error"] or ""),
                f"historique : en attente après 429 ({item['error']})",
            )
            check(deliver() == 0, "immédiatement : aucun nouvel envoi")
            # Délai = max(backoff exponentiel 30 s, retry_after 2,5 s).
            clock["now"] += timedelta(seconds=5)
            check(deliver() == 0, "après retry_after mais avant le backoff : rien")
            clock["now"] += timedelta(seconds=30)
            check(deliver() == 1, "après le backoff : envoi accepté")
            item = client.get(f"{NOTIF}/history").json()["items"][0]
            check(
                item["status"] == "sent" and item["sent_at"],
                "historique : envoyé après le 429",
            )

            # Historique paginé.
            history = track(client.get(f"{NOTIF}/history", params={"page_size": 2}))
            body = history.json()
            check(
                history.status_code == 200
                and body["total"] == 4
                and len(body["items"]) == 2
                and body["page_size"] == 2,
                f"historique paginé : total {body['total']}, 2 par page",
            )
            all_items = client.get(f"{NOTIF}/history").json()["items"]
            summary = sorted((i["type"], i["status"]) for i in all_items)
            print(f"     historique : {summary}")
            check(all(i["status"] == "sent" for i in all_items), "tout est envoyé")

            # Aucun envoi réel : tous les chemins reçus sont ceux du webhook factice.
            check(
                all(p.startswith("/api/webhooks/") for p in discord.paths),
                f"{discord.count()} requêtes reçues, toutes sur le faux Discord",
            )

            # Sans clé maîtresse : 503 sur les secrets, découverte intacte.
            os.environ["ZEROLOOT_MASTER_KEY_FILE"] = str(Path(tmp) / "absente.key")
            other, _ = webhook()
            no_key = client.post(
                f"{NOTIF}/channels", json={"name": "Sans clé", "webhook_url": other}
            )
            check(no_key.status_code == 503, "sans clé : création de canal = 503")
            check(
                client.post(f"{NOTIF}/channels/{channel_id}/test", json={}).status_code
                == 503,
                "sans clé : test = 503",
            )
            offers = client.get(f"{API}/offers", params={"status": "all"})
            check(
                offers.status_code == 200 and offers.json()["total"] == 2,
                "sans clé : GET /offers = 200 (découverte intacte)",
            )
            info = client.get(f"{API}/system/info").json()
            check(
                info["encryption_available"] is False,
                "sans clé : system/info.encryption_available = false",
            )
            settings = client.get(f"{NOTIF}/settings").json()
            check(
                settings["encryption_available"] is False,
                "sans clé : settings.encryption_available = false",
            )

        logging.getLogger().removeHandler(handler)
        leaked = [text for text in responses if token in text or url in text]
        check(not leaked, "URL et jeton absents de toutes les réponses de l'API")
        check(token not in logs.getvalue(), "jeton absent des journaux")

    print("Smoke test phase 4 : OK (aucun appel réseau externe)")


if __name__ == "__main__":
    sys.exit(main())
