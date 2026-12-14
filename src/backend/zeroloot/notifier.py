"""Worker de notifications : mise en file (règles) et envoi Discord (outbox).

Un seul consommateur : `deliver` est protégé par un verrou asyncio et réserve
ses lignes (`pending` → `sending`) dans la base ; l'application tourne dans un
seul processus (D007). Une réservation restée `sending` après un arrêt brutal
est remise en `pending` au démarrage.

Regroupement : les `new_offer` en attente d'un même canal partent ensemble
(10 embeds au plus par message Discord). Chaque message couvre des lignes
précises : dès qu'un message est accepté, ses lignes passent en `sent`. En cas
d'échec au milieu d'un groupe, seules les lignes non encore acceptées sont
réessayées : un message accepté n'est jamais renvoyé. Pour une notification
unique répartie sur plusieurs messages (résumé, offres en cours), le nombre de
messages acceptés est mémorisé (`sent_parts`) et un nouvel essai reprend après.

L'URL du webhook n'est déchiffrée qu'au moment de l'envoi ; elle n'apparaît
jamais dans les journaux, les erreurs enregistrées ni les exceptions.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from . import outbox
from .crypto import CryptoUnavailable, DecryptionError, SecretBox
from .discord import DiscordSender, build_payloads

log = logging.getLogger("zeroloot.notifier")

PURPOSE = "notification_channel.webhook"
MAINTENANCE = timedelta(minutes=15)
RETENTION = timedelta(days=90)
KEY_RETRY = timedelta(minutes=5)
UNEXPECTED_RETRY = timedelta(minutes=1)
BATCH = 50
MAX_PASSES = 5
GROUPED = ("weekly_summary", "current_offers")


def webhook_box() -> SecretBox:
    """Coffre de chiffrement des webhooks ; lève CryptoUnavailable sans clé."""
    return SecretBox.from_env()


def failure(result) -> tuple[str, int | None]:
    """Code d'erreur fermé (outbox.ERRORS) et code HTTP d'un envoi refusé."""
    status = result.status if isinstance(result.status, int) else None
    if status == 429:
        return "rate_limited", None
    if status is None:
        if result.permanent:
            return "invalid_url", None
        return ("timeout" if result.error == "Délai dépassé" else "network"), None
    return ("server" if status >= 500 else "rejected"), status


class Notifier:
    def __init__(self, state):
        # state = app.state : db, settings, clock et discord_sender remplaçables.
        self.state = state
        self.lock = asyncio.Lock()
        self.blocked: dict[int, datetime] = {}
        self.loop_task: asyncio.Task | None = None
        self.last_maintenance: datetime | None = None
        if not hasattr(state, "discord_sender"):
            state.discord_sender = DiscordSender()

    def now(self) -> datetime:
        return self.state.clock()

    @property
    def tz(self):
        return getattr(self.state.settings, "timezone", UTC)

    async def startup(self) -> None:
        with self.state.db.begin() as conn:
            outbox.recover(conn, self.now())
        seconds = getattr(self.state.settings, "notify_interval_seconds", 0)
        if seconds > 0:
            self.loop_task = asyncio.create_task(self.periodic(seconds))

    async def shutdown(self) -> None:
        if self.loop_task is not None:
            self.loop_task.cancel()
            await asyncio.gather(self.loop_task, return_exceptions=True)

    async def periodic(self, seconds: float) -> None:
        while True:
            try:
                now = self.now()
                last = self.last_maintenance
                if last is None or now - last >= MAINTENANCE:
                    self.last_maintenance = now
                    self.maintain(now)
            except Exception as exc:  # noqa: BLE001
                log.error("Maintenance des notifications : %s", type(exc).__name__)
            await self.deliver_safely()
            await asyncio.sleep(seconds)

    def maintain(self, now: datetime) -> None:
        """Rappels, résumé hebdomadaire, annulations et purge (toutes les 15 min)."""
        with self.state.db.begin() as conn:
            outbox.cancel_stale(conn, now)
            outbox.queue_reminders(conn, now)
            outbox.queue_weekly_summary(conn, now, self.tz)
            outbox.purge(conn, now - RETENTION)

    async def after_scan(self) -> None:
        """Annonce les nouvelles offres puis envoie, quel que soit l'état des scans."""
        try:
            with self.state.db.begin() as conn:
                outbox.queue_new_offers(conn, self.now())
        except Exception as exc:  # noqa: BLE001
            log.error("Mise en file des nouvelles offres : %s", type(exc).__name__)
        await self.deliver_safely()

    async def deliver_safely(self) -> None:
        try:
            await self.deliver()
        except Exception as exc:  # noqa: BLE001
            log.error("Envoi des notifications : %s", type(exc).__name__)

    async def deliver(self) -> int:
        """Envoie les notifications dues ; renvoie le nombre de messages acceptés."""
        async with self.lock:
            accepted = 0
            for _ in range(MAX_PASSES):
                now = self.now()
                with self.state.db.begin() as conn:
                    outbox.cancel_stale(conn, now)
                    rows = outbox.reserve(conn, now, BATCH)
                if not rows:
                    break
                try:
                    accepted += await self.process(rows)
                finally:
                    # Filet de sécurité : rien ne reste réservé après un incident.
                    with self.state.db.begin() as conn:
                        outbox.release(
                            conn,
                            [row.id for row in rows],
                            self.now() + UNEXPECTED_RETRY,
                            self.now(),
                        )
                if len(rows) < BATCH:
                    break
            return accepted

    @staticmethod
    def units(rows: list) -> list[list]:
        """Unités d'envoi : les `new_offer` d'un canal ensemble, le reste seul."""
        units: list[list] = []
        grouped: dict[int, list] = {}
        for row in rows:
            if row.type == "new_offer":
                if row.channel_id not in grouped:
                    grouped[row.channel_id] = []
                    units.append(grouped[row.channel_id])
                grouped[row.channel_id].append(row)
            else:
                units.append([row])
        return units

    async def process(self, rows: list) -> int:
        try:
            box = webhook_box()
        except CryptoUnavailable:
            box = None
        now = self.now()
        self.blocked = {k: v for k, v in self.blocked.items() if v > now}
        accepted = 0
        for unit in self.units(rows):
            channel_id = unit[0].channel_id
            ids = [row.id for row in unit]
            now = self.now()
            until = self.blocked.get(channel_id)
            if until is not None and until > now:
                self.release(ids, until)
                continue
            if box is None:
                self.release(ids, now + KEY_RETRY, "key_unavailable")
                continue
            try:
                url = box.decrypt(
                    unit[0].webhook_encrypted, purpose=PURPOSE, ident=str(channel_id)
                )
            except DecryptionError:
                with self.state.db.begin() as conn:
                    outbox.mark_failed(conn, ids, "unreadable", now)
                continue
            count, wait = await self.send_unit(url, unit)
            accepted += count
            if wait:
                self.blocked[channel_id] = self.now() + timedelta(seconds=wait)
        return accepted

    def release(self, ids: list[int], until: datetime, code: str | None = None):
        with self.state.db.begin() as conn:
            outbox.release(conn, ids, until, self.now(), code)

    def parts(self, unit: list) -> tuple[list, int]:
        """Messages à envoyer et lignes couvertes, plus l'indice de reprise."""
        kind = unit[0].type
        if kind == "new_offer":
            payloads = build_payloads(kind, [row.content for row in unit], tz=self.tz)
            parts, index = [], 0
            for payload in payloads:
                size = len(payload.get("embeds", ()))
                parts.append((payload, unit[index : index + size]))
                index += size
            if index != len(unit):
                raise ValueError("Regroupement incohérent")
            return parts, 0
        row = unit[0]
        content = row.content if isinstance(row.content, dict) else {}
        if kind in GROUPED:
            offers = content.get("offers") or []
        elif kind in outbox.REMINDERS:
            offers = [content]
        else:
            offers = []
        payloads = build_payloads(kind, offers, tz=self.tz)
        start = content.get("sent_parts", 0)
        if not isinstance(start, int) or not 0 <= start < len(payloads):
            start = 0
        return [(payload, [row]) for payload in payloads], start

    async def send_unit(self, url: str, unit: list) -> tuple[int, float | None]:
        """Envoie une unité ; renvoie (messages acceptés, attente du canal)."""
        ids = [row.id for row in unit]
        single = len(unit) == 1 and unit[0].type != "new_offer"
        try:
            parts, start = self.parts(unit)
        except Exception as exc:  # noqa: BLE001
            log.error("Mise en forme d'une notification : %s", type(exc).__name__)
            parts, start = [], 0
        if not parts:
            with self.state.db.begin() as conn:
                outbox.mark_failed(conn, ids, "format", self.now())
            return 0, None
        sender = self.state.discord_sender
        accepted = 0
        for index in range(start, len(parts)):
            payload, covered = parts[index]
            last = index == len(parts) - 1
            # Lignes pas encore acceptées, à partir de ce message.
            remaining = (
                ids if single else [row.id for _, rows in parts[index:] for row in rows]
            )
            # Un autre appel API ou scan peut intervenir pendant l'envoi précédent.
            row = covered[0]
            now = self.now()
            with self.state.db.begin() as conn:
                channel = outbox.channel(conn, row.channel_id)
                if channel is None:
                    return accepted, None
                if channel.webhook_encrypted != row.webhook_encrypted or (
                    not channel.enabled and row.type not in outbox.MANUAL
                ):
                    outbox.release(conn, remaining, now, now)
                    return accepted, None
                if row.type in outbox.REMINDERS:
                    error = outbox.reminder_error(conn, row, now)
                    if error:
                        outbox.mark_failed(conn, remaining, error, now, attempted=False)
                        return accepted, None
            try:
                result = await asyncio.to_thread(sender.send, url, payload)
            except Exception as exc:  # noqa: BLE001 - le sender ne doit pas lever
                log.error("Envoi Discord : %s", type(exc).__name__)
                result = None
            now = self.now()
            if result is not None and result.ok:
                accepted += 1
                with self.state.db.begin() as conn:
                    if not single:
                        outbox.mark_sent(conn, [row.id for row in covered], now)
                    elif last:
                        outbox.mark_sent(conn, ids, now)
                    else:
                        outbox.mark_progress(conn, ids[0], index + 1, now)
                wait = result.rate_limit_wait
                if wait and not last:
                    # Limite atteinte : la suite repart après le délai indiqué.
                    rest = ids if single else remaining[len(covered) :]
                    self.release(rest, now + timedelta(seconds=wait))
                    return accepted, wait
                if last:
                    return accepted, wait
                continue
            return accepted, self.fail(result, covered, remaining, now)
        return accepted, None

    def fail(self, result, covered, remaining, now) -> float | None:
        """Applique un échec ; renvoie l'attente imposée au canal (429)."""
        if result is None:
            code, status, permanent, retry_after = "send", None, False, None
        else:
            code, status = failure(result)
            permanent = result.permanent
            retry_after = max(result.retry_after or 0, result.rate_limit_wait or 0)
            if result.status == 429 and not retry_after:
                retry_after = outbox.BACKOFF_BASE
        attempted = [row.id for row in covered]
        untouched = [id for id in remaining if id not in attempted]
        log.warning("Notifications %s : %s", attempted, outbox.error_message(code))
        with self.state.db.begin() as conn:
            if permanent:
                # Webhook supprimé ou refusé : inutile d'essayer le reste.
                outbox.mark_failed(conn, remaining, code, now, status)
                return retry_after
            for id in attempted:
                outbox.mark_retry(
                    conn, id, now, code=code, status=status, delay_seconds=retry_after
                )
            if untouched:
                # Messages pas encore tentés : rendus sans compter de tentative.
                delay = max(retry_after or 0.0, outbox.BACKOFF_BASE)
                outbox.release(conn, untouched, now + timedelta(seconds=delay), now)
        return retry_after
