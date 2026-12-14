"""Planificateur de découverte en processus (une seule boucle asyncio)."""

import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import func, insert, select, update

from .connectors import Connector, ConnectorDegraded, ConnectorError
from .ownership import check_accounts
from .store import short, sync_platforms, upsert_offers
from .tables import platforms, scan_runs

log = logging.getLogger("zeroloot.scheduler")
INTERRUPTED = "Scan interrompu"
UNEXPECTED = "Erreur inattendue du connecteur"
MAX_SLEEP = 3600.0


class Scanner:
    """Lance les scans ; un seul scan à la fois (verrou en mémoire)."""

    def __init__(self, state):
        # state = app.state : db, settings, connectors et clock y sont remplaçables.
        self.state = state
        self.task: asyncio.Task | None = None
        self.loop_task: asyncio.Task | None = None
        self.last_attempt: datetime | None = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def now(self) -> datetime:
        return self.state.clock()

    async def startup(self) -> None:
        with self.state.db.begin() as conn:
            conn.execute(
                update(scan_runs)
                .where(scan_runs.c.status == "running")
                .values(status="error", finished_at=self.now(), message=INTERRUPTED)
            )
        hours = self.state.settings.scan_interval_hours
        if hours > 0:
            self.loop_task = asyncio.create_task(self.periodic(timedelta(hours=hours)))

    async def shutdown(self) -> None:
        tasks = [task for task in (self.loop_task, self.task) if task is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def start(self, trigger: str) -> bool:
        """Démarre un scan en arrière-plan ; False si un scan est déjà en cours."""
        if self.running:
            return False
        self.task = asyncio.create_task(self.scan(trigger))
        return True

    async def periodic(self, interval: timedelta) -> None:
        first = True
        while True:
            with self.state.db.connect() as conn:
                last = conn.scalar(select(func.max(scan_runs.c.started_at)))
            if self.last_attempt is not None:
                last = max(filter(None, (last, self.last_attempt)))
            wait = (
                0.0 if last is None else (last + interval - self.now()).total_seconds()
            )
            if wait <= 0:
                self.start("startup" if first else "scheduled")
                if self.task is not None:
                    await asyncio.gather(self.task, return_exceptions=True)
            else:
                await asyncio.sleep(min(wait, MAX_SLEEP))
            first = False

    async def scan(self, trigger: str) -> None:
        self.last_attempt = self.now()
        connectors = list(self.state.connectors)
        with self.state.db.begin() as conn:
            sync_platforms(conn, connectors)
        for connector in connectors:
            try:
                await self.scan_one(connector, trigger)
            except Exception as exc:  # noqa: BLE001 - base indisponible, etc.
                log.error("Scan %s : %s", connector.slug, type(exc).__name__)
        # Possession (comptes Steam) avant les annonces, pour ne pas notifier une
        # offre déjà possédée ; un échec n'empêche jamais les notifications.
        try:
            await check_accounts(self.state)
        except Exception as exc:  # noqa: BLE001
            log.error("Vérification de possession : %s", type(exc).__name__)
        # Notifications : une offre détectée reste annoncée quel que soit l'état
        # des connecteurs (D008).
        notifier = getattr(self.state, "notifier", None)
        if notifier is not None:
            try:
                await notifier.after_scan()
            except Exception as exc:  # noqa: BLE001
                log.error("Notifications après scan : %s", type(exc).__name__)

    async def scan_one(self, connector: Connector, trigger: str) -> None:
        started = self.now()
        with self.state.db.begin() as conn:
            run_id = conn.execute(
                insert(scan_runs).values(
                    connector=connector.slug,
                    trigger=trigger,
                    started_at=started,
                    status="running",
                    offers_found=0,
                )
            ).inserted_primary_key[0]
        found = 0
        message = None
        try:
            discovered = await asyncio.to_thread(connector.discover)
            with self.state.db.begin() as conn:
                platform_id = conn.scalar(
                    select(platforms.c.id).where(platforms.c.slug == connector.slug)
                )
                found = upsert_offers(conn, platform_id, discovered, started)
            status = "ok"
        except ConnectorDegraded as exc:
            status, message = "degraded", short(str(exc)) or "Connecteur dégradé"
        except ConnectorError as exc:
            status, message = "error", short(str(exc)) or "Erreur du connecteur"
        except asyncio.CancelledError:
            self.finish(connector.slug, run_id, "error", 0, INTERRUPTED)
            raise
        except Exception as exc:  # noqa: BLE001 - isolement par connecteur
            # Seul le type est journalisé : le texte pourrait contenir des données.
            log.error("Connecteur %s : %s", connector.slug, type(exc).__name__)
            status, message = "error", UNEXPECTED
        self.finish(connector.slug, run_id, status, found, message)
        log.info("Scan %s : %s (%d offres)", connector.slug, status, found)

    def finish(self, slug, run_id, status, found, message) -> None:
        finished = self.now()
        platform = {"state": status, "last_scan_at": finished, "last_message": message}
        if status == "ok":
            platform["last_success_at"] = finished
        try:
            with self.state.db.begin() as conn:
                conn.execute(
                    update(scan_runs)
                    .where(scan_runs.c.id == run_id)
                    .values(
                        status=status,
                        finished_at=finished,
                        offers_found=found,
                        message=message,
                    )
                )
                conn.execute(
                    update(platforms).where(platforms.c.slug == slug).values(**platform)
                )
        except Exception as exc:  # noqa: BLE001
            log.error("Enregistrement du scan %s : %s", slug, type(exc).__name__)
