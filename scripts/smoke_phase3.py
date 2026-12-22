"""Smoke test hors ligne de la phase 3 (découverte sans compte).

Exécution, depuis la racine du dépôt :

    uv run --project src/backend python scripts/smoke_phase3.py

- Données dans un dossier temporaire supprimé à la fin.
- Planificateur désactivé (ZEROLOOT_SCAN_INTERVAL_HOURS=0).
- Les connecteurs réels (Epic, Steam, GOG) lisent les fixtures de
  src/backend/tests/fixtures ; urllib.request.urlopen est bloqué : aucun
  appel réseau n'est possible.
- Mot de passe généré à l'exécution, jamais affiché.
"""

import os
import secrets
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "src" / "backend" / "tests" / "fixtures"
API = "/api/v1"
NOW = datetime(2026, 12, 13, 12, 0)  # UTC naïf, comme app.state.clock
sys.path.insert(0, str(ROOT / "src" / "backend"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def no_network(*args, **kwargs):
    raise AssertionError("Accès réseau interdit pendant le smoke test")


urllib.request.urlopen = no_network


def check(condition: bool, label: str) -> None:
    print(("OK   " if condition else "ECHEC") + " " + label)
    if not condition:
        raise SystemExit(1)


def build_connectors(gate: threading.Event, entered: threading.Event):
    from zeroloot.connectors import epic, gog, steam

    paths = {
        epic.URL: "epic/promotions.json",
        steam.SEARCH + "&category1=998": "steam/games.json",
        steam.SEARCH + "&category1=21": "steam/dlc.json",
        **{steam.DETAILS.format(i): f"steam/{i}.json" for i in range(101, 106)},
        gog.URL: "gog/home.html",
    }

    def fetch(url: str) -> bytes:
        if url == epic.URL and not gate.is_set():
            # Premier scan : retenu tant que le test du 409 n'est pas fait.
            entered.set()
            if not gate.wait(10):
                raise AssertionError("Verrou du smoke test jamais relâché")
        return (FIXTURES / paths[url]).read_bytes()

    def pause(seconds: float) -> None:
        return None

    return [
        epic.EpicConnector(fetch, pause),
        steam.SteamConnector(fetch, pause),
        gog.GogConnector(fetch, pause),
    ]


def wait_idle(client) -> None:
    for _ in range(1000):
        if not client.get(f"{API}/scans").json()["running"]:
            return
        time.sleep(0.01)
    check(False, "le scan se termine")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="zeroloot-smoke-") as data:
        os.environ.update(
            ZEROLOOT_DATA_DIR=data,
            ZEROLOOT_SCAN_INTERVAL_HOURS="0",
            ZEROLOOT_COOKIE_SECURE="false",
        )
        os.environ.pop("ZEROLOOT_STATIC_DIR", None)
        os.environ.pop("ZEROLOOT_MASTER_KEY_FILE", None)

        from fastapi.testclient import TestClient
        from zeroloot import main as app_module

        gate, entered = threading.Event(), threading.Event()
        connectors = build_connectors(gate, entered)
        app_module.all_connectors = lambda: connectors

        with TestClient(app_module.app) as client:
            # Horloge figée : les dates des fixtures restent valides dans le temps.
            app_module.app.state.clock = lambda: NOW
            check(client.get("/health").status_code == 200, "GET /health = 200")
            check(
                client.get(f"{API}/offers").status_code == 401,
                "GET /offers sans session = 401",
            )
            password = secrets.token_urlsafe(24)
            setup = client.post(
                f"{API}/auth/setup", json={"username": "admin", "password": password}
            )
            check(setup.status_code == 200, "setup du compte = 200")

            platforms = client.get(f"{API}/platforms").json()["items"]
            check(
                [p["slug"] for p in platforms] == ["epic", "steam", "gog"]
                and all(p["state"] == "unknown" for p in platforms),
                "GET /platforms avant scan : 3 plateformes, état unknown",
            )
            check(
                client.post(f"{API}/scans", content="{}").status_code == 415,
                "POST /scans sans Content-Type JSON = 415",
            )

            started = client.post(f"{API}/scans", json={})
            check(
                started.status_code == 202 and started.json() == {"status": "started"},
                "POST /scans {} = 202 {status: started}",
            )
            check(entered.wait(10), "le scan atteint le connecteur Epic")
            check(client.get(f"{API}/scans").json()["running"], "running = true")
            conflict = client.post(f"{API}/scans", json={})
            check(
                conflict.status_code == 409, "second POST /scans pendant le scan = 409"
            )
            gate.set()
            wait_idle(client)

            scans = client.get(f"{API}/scans").json()
            by_connector = {run["connector"]: run for run in scans["items"]}
            check(
                scans["total"] == 3
                and set(by_connector) == {"epic", "steam", "gog"}
                and all(run["status"] == "ok" for run in scans["items"])
                and all(run["trigger"] == "manual" for run in scans["items"]),
                "GET /scans : 3 exécutions manuelles au statut ok",
            )
            counts = {slug: run["offers_found"] for slug, run in by_connector.items()}
            print(f"     offres trouvées par connecteur : {counts}")

            offers = client.get(f"{API}/offers", params={"status": "all"}).json()
            check(
                offers["total"] == len(offers["items"]) > 0,
                "GET /offers?status=all non vide",
            )
            fields = {
                "id", "platform", "platform_name", "external_id", "title", "kind",
                "ownership", "license_platform", "url", "image_url", "starts_at",
                "ends_at", "first_seen_at", "last_seen_at", "status",
                "account_ownership",  # phase 5 (D009), liste vide sans compte
                "mark",  # D011, null sans marquage manuel
            }  # fmt: skip
            check(
                all(set(item) == fields for item in offers["items"]),
                "champs des offres conformes au type Offer du frontend",
            )
            check(
                {item["platform"] for item in offers["items"]}
                == {"epic", "steam", "gog"},
                "offres des trois plateformes présentes",
            )
            check(
                all(item["url"].startswith("https://") for item in offers["items"]),
                "liens officiels en https",
            )
            summary = sorted(
                (item["platform"], item["kind"], item["status"], item["title"])
                for item in offers["items"]
            )
            for row in summary:
                print("     " + " | ".join(row))
            dlc = client.get(f"{API}/offers", params={"status": "all", "kind": "dlc"})
            check(
                all(item["kind"] == "dlc" for item in dlc.json()["items"]),
                "filtre kind=dlc",
            )
            ends = [
                item["ends_at"]
                for item in client.get(f"{API}/offers").json()["items"]
                if item["ends_at"]
            ]
            check(ends == sorted(ends), "offres courantes triées par ends_at")

            platforms = client.get(f"{API}/platforms").json()["items"]
            check(
                all(
                    p["state"] == "ok"
                    and p["last_scan"]["status"] == "ok"
                    and p["last_success_at"]
                    for p in platforms
                ),
                "GET /platforms après scan : état ok et dernier scan renseigné",
            )

            # Second scan : déduplication, l'historique ne grossit pas.
            check(
                client.post(f"{API}/scans", json={}).status_code == 202,
                "second scan = 202",
            )
            wait_idle(client)
            again = client.get(f"{API}/offers", params={"status": "all"}).json()
            check(
                again["total"] == offers["total"],
                "déduplication (plateforme, external_id)",
            )
            check(
                client.get(f"{API}/scans").json()["total"] == 6,
                "historique des scans : 6",
            )

            # Limitation des tentatives de connexion.
            wrong = {"username": "intrus", "password": secrets.token_urlsafe(24)}
            codes = []
            limited = None
            for _ in range(10):
                result = client.post(f"{API}/auth/login", json=wrong)
                codes.append(result.status_code)
                if result.status_code == 429:
                    limited = result
                    break
            check(
                limited is not None
                and limited.headers.get("retry-after", "").isdigit(),
                f"login : 429 + Retry-After après échecs répétés ({codes})",
            )
            ok = client.post(
                f"{API}/auth/login", json={"username": "admin", "password": password}
            )
            check(
                ok.status_code == 200, "login de l'admin toujours possible (autre nom)"
            )

    print("Smoke test phase 3 : OK (aucun appel réseau)")


if __name__ == "__main__":
    sys.exit(main())
