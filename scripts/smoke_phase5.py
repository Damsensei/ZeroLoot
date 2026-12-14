"""Smoke test hors ligne de la phase 5 (comptes Steam, possession).

Exécution, depuis la racine du dépôt :

    uv run --project src/backend python scripts/smoke_phase5.py

- Données et clé maîtresse dans un dossier temporaire supprimé à la fin.
- Planificateurs désactivés (ZEROLOOT_SCAN_INTERVAL_HOURS=0,
  ZEROLOOT_NOTIFY_INTERVAL_SECONDS=0) : scans déclenchés par l'API.
- Faux serveur local sur 127.0.0.1 : GET = faux Steam (GetOwnedGames),
  POST = faux Discord. Le vrai `SteamApiClient` et le vrai `DiscordSender` sont
  utilisés ; seul leur `opener` est remplacé pour viser le serveur local. Toute
  ouverture d'URL hors de 127.0.0.1 (urlopen et OpenerDirector.open) fait
  échouer le script.
- Connecteur « steam » factice en mémoire : aucun store contacté.
- Clés Web API, SteamID64, mot de passe et webhook générés à l'exécution,
  jamais affichés.
"""

import base64
import contextlib
import io
import json
import logging
import os
import secrets
import sqlite3
import sys
import tempfile
import threading
import urllib.request
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
API = "/api/v1"
ACCOUNTS = API + "/accounts"
NOTIF = API + "/notifications"
STEAM_PATH = "/IPlayerService/GetOwnedGames/v1/"
DOCUMENTED = {"key", "steamid", "include_appinfo", "include_played_free_games"}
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

COUNT = {"ok": 0}


def check(condition: bool, label: str) -> None:
    print(("OK   " if condition else "ECHEC") + " " + label)
    if not condition:
        raise SystemExit(1)
    COUNT["ok"] += 1


# --- Valeurs générées ---------------------------------------------------------


def api_key() -> str:
    return secrets.token_hex(16)  # 32 caractères hexadécimaux


def steam_id() -> str:
    return "7656119" + f"{secrets.randbelow(10**10):010d}"


def webhook() -> tuple[str, str]:
    token = secrets.token_urlsafe(48)
    ident = 10**17 + secrets.randbelow(9 * 10**17)
    return f"https://discord.com/api/webhooks/{ident}/{token}", token


# --- Faux Steam + faux Discord (127.0.0.1) -------------------------------------


class FakeServer:
    """GET : GetOwnedGames simulé ; POST : webhook Discord simulé (204)."""

    def __init__(self):
        self.valid_keys: set[str] = set()
        self.libraries: dict[str, list[int] | None] = {}  # None = privée
        self.steam_queries: list[dict] = []
        self.steam_paths: list[str] = []
        self.discord: list[dict] = []
        self.lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parts = urlsplit(self.path)
                query = parse_qs(parts.query)
                with fake.lock:
                    fake.steam_paths.append(parts.path)
                    fake.steam_queries.append(query)
                    key = query.get("key", [""])[0]
                    sid = query.get("steamid", [""])[0]
                    if key not in fake.valid_keys:
                        status, body = 401, b"<html>Unauthorized</html>"
                    else:
                        library = fake.libraries.get(sid)
                        response = (
                            {}
                            if library is None
                            else {
                                "game_count": len(library),
                                "games": [{"appid": a} for a in library],
                            }
                        )
                        status = 200
                        body = json.dumps({"response": response}).encode()
                self._reply(status, body)

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length))
                with fake.lock:
                    fake.discord.append(body)
                self._reply(204, b"")

            def _reply(self, status: int, body: bytes):
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                return None

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.local = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()

    def _redirect(self, request, hosts: set[str]) -> urllib.request.Request:
        parts = urlsplit(request.full_url)
        if parts.scheme != "https" or parts.hostname not in hosts:
            check(False, f"le client vise {sorted(hosts)}")
        target = f"http://127.0.0.1:{self.port}{parts.path}"
        if parts.query:
            target += "?" + parts.query
        return urllib.request.Request(
            target,
            data=request.data,
            method=request.get_method(),
            headers=dict(request.header_items()),
        )

    def steam_opener(self):
        """Opener du SteamApiClient : l'URL vue par le client reste celle de Steam."""

        def open_local(request, timeout=None):
            original = request.full_url
            response = self.local.open(
                self._redirect(request, {"api.steampowered.com"}), timeout=timeout
            )
            return _SameUrl(response, original)

        return open_local

    def discord_opener(self):
        def open_local(request, timeout=None):
            redirected = self._redirect(request, {"discord.com", "discordapp.com"})
            return self.local.open(redirected, timeout=timeout)

        return open_local


class _SameUrl:
    """Réponse locale présentée sous l'URL d'origine (contrôle de domaine du client)."""

    def __init__(self, inner, url: str):
        self._inner = inner
        self._url = url
        self.status = inner.status

    def geturl(self) -> str:
        return self._url

    def read(self, *args):
        return self._inner.read(*args)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._inner.close()


# --- Connecteur « steam » factice --------------------------------------------


def build_connector():
    from zeroloot.connectors import Connector, DiscoveredOffer

    class FakeSteam(Connector):
        slug = "steam"
        name = "Steam"

        def __init__(self):
            super().__init__(fetch=self.forbidden, sleep=lambda s: None)
            self.offers: list[DiscoveredOffer] = []

        @staticmethod
        def forbidden(url):
            raise AssertionError("Accès réseau interdit")

        def discover(self):
            return list(self.offers)

    def offer(appid: int, title: str, kind: str = "game") -> DiscoveredOffer:
        return DiscoveredOffer(
            platform="steam",
            external_id=str(appid),
            title=title,
            kind=kind,
            url=f"https://store.steampowered.com/app/{appid}/",
            starts_at=datetime(2026, 12, 1, tzinfo=UTC),
            ends_at=datetime(2026, 12, 24, tzinfo=UTC),
        )

    return FakeSteam(), offer


# --- Scénario -----------------------------------------------------------------


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="zeroloot-smoke5-") as tmp:
        key_file = Path(tmp) / "master.key"
        key_file.write_bytes(base64.b64encode(os.urandom(32)))
        db_path = Path(tmp) / "data" / "zeroloot.db"
        os.environ.update(
            ZEROLOOT_DATA_DIR=str(db_path.parent),
            ZEROLOOT_SCAN_INTERVAL_HOURS="0",
            ZEROLOOT_NOTIFY_INTERVAL_SECONDS="0",
            ZEROLOOT_COOKIE_SECURE="false",
            ZEROLOOT_MASTER_KEY_FILE=str(Path(tmp) / "absente.key"),
            TZ="UTC",
        )
        os.environ.pop("ZEROLOOT_STATIC_DIR", None)

        logs = io.StringIO()
        handler = logging.StreamHandler(logs)
        logging.getLogger().addHandler(handler)
        logging.getLogger().setLevel(logging.DEBUG)

        try:
            urllib.request.urlopen("https://api.steampowered.com/")
            guarded = False
        except AssertionError:
            guarded = True
        check(guarded, "garde réseau : urlopen vers l'extérieur échoue")

        from fastapi.testclient import TestClient
        from zeroloot import main as app_module
        from zeroloot.discord import DiscordSender
        from zeroloot.steam_api import SteamApiClient

        connector, offer = build_connector()
        app_module.all_connectors = lambda: [connector]

        good_key, bad_key, private_key = api_key(), api_key(), api_key()
        sid_main, sid_private, sid_bad = steam_id(), steam_id(), steam_id()
        secrets_list = [good_key, bad_key, private_key, sid_main, sid_private, sid_bad]
        url, token = webhook()
        responses: list[str] = []

        def track(response):
            responses.append(response.text)
            return response

        def db_rows(sql: str, *params):
            with contextlib.closing(sqlite3.connect(db_path)) as conn:
                return conn.execute(sql, params).fetchall()

        with FakeServer() as fake, TestClient(app_module.app) as client:
            state = app_module.app.state
            clock = {"now": T0}
            state.clock = lambda: clock["now"]
            state.steam_client = SteamApiClient(timeout=5, opener=fake.steam_opener())
            state.discord_sender = DiscordSender(
                timeout=5, opener=fake.discord_opener()
            )
            fake.valid_keys = {good_key, private_key}
            # 10, 30 : jeux possédés ; 20 : jeu non possédé ; 40 : DLC (jamais listé).
            fake.libraries = {sid_main: [10, 30, 999], sid_private: None}

            def scan() -> None:
                started = client.post(f"{API}/scans", json={})
                check(started.status_code == 202, "POST /scans = 202")
                for _ in range(500):
                    if not client.get(f"{API}/scans").json()["running"]:
                        return
                    threading.Event().wait(0.01)
                check(False, "le scan se termine")

            def statuses(account_id: int) -> dict[str, str]:
                items = track(client.get(f"{API}/offers")).json()["items"]
                return {
                    item["title"]: entry["status"]
                    for item in items
                    for entry in item["account_ownership"]
                    if entry["account_id"] == account_id
                }

            password = secrets.token_urlsafe(24)
            setup = client.post(
                f"{API}/auth/setup", json={"username": "admin", "password": password}
            )
            check(setup.status_code == 200, "setup du compte admin = 200")

            # Sans clé maîtresse : création impossible, message clair.
            body = {"label": "Principal", "steam_id": sid_main, "api_key": good_key}
            no_key = track(client.post(ACCOUNTS, json=body))
            check(
                no_key.status_code == 503
                and "ZEROLOOT_MASTER_KEY_FILE" in no_key.json()["detail"],
                "sans clé maîtresse : création de compte = 503, message clair",
            )
            os.environ["ZEROLOOT_MASTER_KEY_FILE"] = str(key_file)

            # Validation : SteamID invalide / URL vanity refusés (422).
            vanity = dict(body, steam_id="https://steamcommunity.com/id/quelquun")
            check(
                track(client.post(ACCOUNTS, json=vanity)).status_code == 422,
                "URL personnalisée (vanity) refusée = 422",
            )

            # Création (URL /profiles/) : secret jamais renvoyé.
            profile = dict(
                body, steam_id=f"https://steamcommunity.com/profiles/{sid_main}"
            )
            created = track(client.post(ACCOUNTS, json=profile))
            check(created.status_code == 201, "création du compte = 201")
            account = created.json()
            main_id = account["id"]
            check(
                "api_key" not in account
                and good_key not in created.text
                and sid_main not in created.text
                and account["key_hint"] == "••••" + good_key[-4:]
                and account["steam_id"] == "••••" + sid_main[-4:]
                and account["state"] == "unknown",
                "réponse : ni clé ni SteamID complet, indices masqués",
            )
            stored = db_rows(
                "SELECT secret, public_id FROM platform_accounts WHERE id = ?", main_id
            )
            check(
                stored
                and stored[0][0].startswith("v1.")
                and good_key not in stored[0][0]
                and stored[0][1] == sid_main,
                "en base : jeton chiffré 'v1.', clé absente en clair",
            )

            # Canal Discord (créé avant les offres : annonces actives).
            clock["now"] = T0 + timedelta(minutes=1)
            channel = track(
                client.post(
                    f"{NOTIF}/channels", json={"name": "Salon", "webhook_url": url}
                )
            )
            check(channel.status_code == 201, "création du canal Discord = 201")
            settings = client.get(f"{ACCOUNTS}/settings").json()
            check(
                settings == {"notify_skip_owned": True},
                "réglage notify_skip_owned activé par défaut",
            )

            # Scan : possession vérifiée avant les annonces.
            clock["now"] = T0 + timedelta(minutes=2)
            connector.offers = [
                offer(10, "Jeu Possédé"),
                offer(20, "Jeu Non Possédé"),
                offer(40, "Extension", kind="dlc"),
            ]
            scan()
            got = statuses(main_id)
            check(got.get("Jeu Possédé") == "owned", "appid présent : owned")
            check(
                got.get("Jeu Non Possédé") == "not_owned",
                "jeu absent d'une bibliothèque lisible : not_owned",
            )
            check(got.get("Extension") == "unknown", "DLC : unknown (jamais not_owned)")
            offers_body = client.get(f"{API}/offers").json()["items"]
            check(
                all(o["ownership"] == "permanent" for o in offers_body)
                and all(
                    set(e) == {"account_id", "account_label", "status", "checked_at"}
                    for o in offers_body
                    for e in o["account_ownership"]
                ),
                "account_ownership distinct de ownership, champs attendus",
            )
            announced = sorted(
                e["title"] for m in fake.discord for e in m.get("embeds", [])
            )
            check(
                announced == ["Extension", "Jeu Non Possédé"],
                f"notifications : offre possédée non annoncée ({announced})",
            )

            # Requêtes Steam : endpoint officiel, paramètres documentés uniquement.
            check(
                fake.steam_paths
                and all(p == STEAM_PATH for p in fake.steam_paths)
                and all(set(q) <= DOCUMENTED for q in fake.steam_queries)
                and all("appids_filter" not in q for q in fake.steam_queries),
                f"{len(fake.steam_paths)} requête(s) Steam : endpoint et paramètres documentés",
            )

            # Vérification à la demande : 202.
            clock["now"] = T0 + timedelta(minutes=3)
            before = len(fake.steam_paths)
            queued = client.post(f"{ACCOUNTS}/{main_id}/check", json={})
            check(
                queued.status_code == 202 and queued.json() == {"status": "queued"},
                "POST /accounts/{id}/check = 202 {status: queued}",
            )
            listed = {a["id"]: a for a in track(client.get(ACCOUNTS)).json()}
            check(
                len(fake.steam_paths) == before + 1
                and listed[main_id]["state"] == "ok"
                and listed[main_id]["last_checked_at"].startswith("2026-12-14T10:03"),
                "vérification effectuée : état ok, dernier contrôle mis à jour",
            )

            # Bibliothèque privée : tout inconnu, état unknown.
            private = track(
                client.post(
                    ACCOUNTS,
                    json={
                        "label": "Privé",
                        "steam_id": sid_private,
                        "api_key": private_key,
                    },
                )
            )
            private_id = private.json()["id"]
            client.post(f"{ACCOUNTS}/{private_id}/check", json={})
            listed = {a["id"]: a for a in track(client.get(ACCOUNTS)).json()}
            got = statuses(private_id)
            check(
                listed[private_id]["state"] == "unknown"
                and got
                and set(got.values()) == {"unknown"},
                "bibliothèque privée : état unknown, statuts unknown (jamais not_owned)",
            )

            # Clé refusée (401) : état error, message générique, aucun statut.
            bad = track(
                client.post(
                    ACCOUNTS,
                    json={"label": "Refusé", "steam_id": sid_bad, "api_key": bad_key},
                )
            )
            bad_id = bad.json()["id"]
            client.post(f"{ACCOUNTS}/{bad_id}/check", json={})
            listed = {a["id"]: a for a in track(client.get(ACCOUNTS)).json()}
            check(
                listed[bad_id]["state"] == "error"
                and listed[bad_id]["message"] == "Clé Web API refusée par Steam"
                and not statuses(bad_id),
                "401 : état error, message générique, aucun statut enregistré",
            )

            # Compte désactivé : check = 409.
            disabled = client.patch(f"{ACCOUNTS}/{bad_id}", json={"enabled": False})
            check(
                disabled.status_code == 200
                and client.post(f"{ACCOUNTS}/{bad_id}/check", json={}).status_code
                == 409,
                "compte désactivé : check = 409",
            )
            client.request("DELETE", f"{ACCOUNTS}/{private_id}", json={})

            # Réglage désactivé : une offre possédée est annoncée.
            off = client.put(f"{ACCOUNTS}/settings", json={"notify_skip_owned": False})
            check(
                off.status_code == 200 and off.json() == {"notify_skip_owned": False},
                "PUT /accounts/settings : notify_skip_owned = false",
            )
            clock["now"] = T0 + timedelta(minutes=4)
            before = len(fake.discord)
            connector.offers.append(offer(30, "Autre Jeu Possédé"))
            scan()
            check(
                statuses(main_id).get("Autre Jeu Possédé") == "owned",
                "nouvelle offre possédée : owned",
            )
            new_titles = sorted(
                e["title"] for m in fake.discord[before:] for e in m.get("embeds", [])
            )
            # Le filtre est réévalué à chaque scan : l'offre possédée écartée au
            # premier scan (jamais mise en file) part aussi, une seule fois.
            check(
                new_titles == ["Autre Jeu Possédé", "Jeu Possédé"],
                f"réglage désactivé : les offres possédées sont annoncées ({new_titles})",
            )
            before = len(fake.discord)
            scan()
            check(len(fake.discord) == before, "scan suivant : aucun doublon")

            # Suppression : cascade sur les statuts.
            check(
                db_rows("SELECT COUNT(*) FROM ownership WHERE account_id = ?", main_id)[
                    0
                ][0]
                == 4,
                "avant suppression : 4 statuts pour le compte",
            )
            check(
                client.delete(f"{ACCOUNTS}/{main_id}").status_code == 415,
                "DELETE sans corps JSON = 415 (le frontend envoie {})",
            )
            deleted = client.request("DELETE", f"{ACCOUNTS}/{main_id}", json={})
            check(deleted.status_code == 204, "DELETE /accounts/{id} = 204")
            check(
                db_rows("SELECT COUNT(*) FROM ownership WHERE account_id = ?", main_id)[
                    0
                ][0]
                == 0
                and not statuses(main_id),
                "suppression : statuts effacés, compte absent de /offers",
            )
            check(
                client.post(f"{ACCOUNTS}/{main_id}/check", json={}).status_code == 404,
                "check d'un compte supprimé = 404",
            )

        logging.getLogger().removeHandler(handler)
        captured = logs.getvalue()
        check(
            not [t for t in responses if any(s in t for s in secrets_list)],
            "clés et SteamID absents de toutes les réponses suivies de l'API",
        )
        check(
            not any(s in captured for s in secrets_list) and token not in captured,
            "clés, SteamID et jeton de webhook absents des journaux",
        )

    print(f"Smoke test phase 5 : OK ({COUNT['ok']} contrôles, aucun appel externe)")


if __name__ == "__main__":
    sys.exit(main())
