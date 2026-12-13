"""File persistante des notifications (outbox) et règles de mise en file.

Fonctions pures : elles prennent une connexion SQLAlchemy `conn` et une date
`now` en UTC naïf (comme `store.utcnow`), sans réseau, sans chiffrement et sans
boucle asyncio. Le worker (planificateur) et l'API s'appuient dessus.

Règles :
- anti-inondation : une offre n'est annoncée (`new_offer`) que si elle a été vue
  pour la première fois après la création du canal ; l'envoi des offres déjà en
  cours passe par `queue_current_offers` (un seul message récapitulatif) ;
- une offre est notifiable quel que soit l'état du connecteur ou de la
  plateforme : seuls comptent sa période et sa présence au dernier scan réussi ;
- la déduplication repose sur la contrainte UNIQUE (channel_id, dedup_key).
"""

import re
from datetime import datetime, timedelta, tzinfo
from uuid import uuid4

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .store import aware, last_ok_scans, offer_status
from .tables import notification_channels, notifications, offers, platforms, settings

TYPES = (
    "new_offer",
    "reminder_3d",
    "reminder_1d",
    "reminder_6h",
    "weekly_summary",
    "current_offers",
    "test",
)
REMINDERS = ("reminder_3d", "reminder_1d", "reminder_6h")
# Types déclenchés explicitement par l'utilisateur : envoyés même si le canal
# est désactivé (bouton « Tester », « Envoyer les offres en cours »).
MANUAL = ("test", "current_offers")
# Types liés à une offre précise : annulés si l'offre n'est plus disponible.
OFFER_BOUND = ("new_offer", *REMINDERS)

MAX_ATTEMPTS = 5
BACKOFF_BASE = 30.0
BACKOFF_MAX = 3600.0
MAX_ERROR = 200
STALE = "Offre plus disponible"

# (borne basse exclue, borne haute incluse, type, préférence du canal)
WINDOWS = (
    (timedelta(0), timedelta(hours=6), "reminder_6h"),
    (timedelta(hours=6), timedelta(hours=24), "reminder_1d"),
    (timedelta(hours=24), timedelta(hours=72), "reminder_3d"),
)

SETTINGS_KEY = "notifications"
DEFAULT_SETTINGS = {"weekly_summary_day": 0, "weekly_summary_hour": 9}
SETTINGS_RANGES = {"weekly_summary_day": range(7), "weekly_summary_hour": range(24)}

URL_PATTERN = re.compile(r"\b(?:https?|wss?)://\S+", re.IGNORECASE)


# --- Aides -------------------------------------------------------------------


def clean_error(error: str | None) -> str | None:
    """Erreur courte, sur une ligne, sans aucune URL (le webhook est un secret)."""
    text = URL_PATTERN.sub("[url]", " ".join((error or "").split()))
    return text[:MAX_ERROR] or None


def backoff_delay(attempts: int) -> float:
    """Délai avant le prochain essai après `attempts` échecs (30 s, 60 s… ≤ 1 h)."""
    return min(BACKOFF_BASE * 2 ** max(attempts - 1, 0), BACKOFF_MAX)


def offer_rows(conn) -> list:
    return list(
        conn.execute(
            select(
                offers,
                platforms.c.slug.label("platform_slug"),
                platforms.c.name.label("platform_name"),
            ).join(platforms, platforms.c.id == offers.c.platform_id)
        )
    )


def is_live(offer_row, now: datetime, last_ok: datetime | None) -> bool:
    """Offre active ET encore présente au dernier scan réussi de sa plateforme."""
    if offer_status(offer_row, now, last_ok) != "active":
        return False
    return last_ok is None or offer_row.last_seen_at >= last_ok


def live_offers(conn, now: datetime) -> list:
    last_ok = last_ok_scans(conn)
    rows = [
        row
        for row in offer_rows(conn)
        if is_live(row, now, last_ok.get(row.platform_slug))
    ]
    return sorted(rows, key=lambda row: (row.ends_at is None, row.ends_at, row.id))


def snapshot(offer_row) -> dict:
    """Instantané JSON d'une offre, suffisant pour formater le message."""
    ends_at = aware(offer_row.ends_at)
    return {
        "offer_id": offer_row.id,
        "title": offer_row.title,
        "platform": offer_row.platform_name,
        "platform_slug": offer_row.platform_slug,
        "kind": offer_row.kind,
        "url": offer_row.url,
        "image_url": offer_row.image_url,
        "ends_at": ends_at.isoformat() if ends_at else None,
    }


def channel_matches(channel_row, offer_snapshot: dict) -> bool:
    """Filtres plateforme / type du canal (liste vide ou absente = tout)."""
    allowed_platforms = channel_row.platforms or []
    allowed_kinds = channel_row.kinds or []
    return (
        not allowed_platforms or offer_snapshot["platform_slug"] in allowed_platforms
    ) and (not allowed_kinds or offer_snapshot["kind"] in allowed_kinds)


def active_channels(conn, preference: str | None = None) -> list:
    query = select(notification_channels).where(notification_channels.c.enabled)
    if preference is not None:
        query = query.where(notification_channels.c[preference])
    return list(conn.execute(query.order_by(notification_channels.c.id)))


def channel(conn, channel_id: int):
    return conn.execute(
        select(notification_channels).where(notification_channels.c.id == channel_id)
    ).one_or_none()


# --- Mise en file ------------------------------------------------------------


def enqueue(
    conn,
    *,
    channel_id: int,
    type: str,
    dedup_key: str,
    content: dict,
    offer_id: int | None = None,
    now: datetime,
) -> int | None:
    """Ajoute une notification `pending` ; renvoie son id, ou None si doublon."""
    if type not in TYPES:
        raise ValueError(f"Type de notification inconnu : {type}")
    statement = (
        sqlite_insert(notifications)
        .values(
            channel_id=channel_id,
            type=type,
            offer_id=offer_id,
            dedup_key=dedup_key,
            content=content,
            status="pending",
            attempts=0,
            next_attempt_at=now,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing(index_elements=["channel_id", "dedup_key"])
        .returning(notifications.c.id)
    )
    return conn.execute(statement).scalar_one_or_none()


def queue_new_offers(conn, now: datetime) -> int:
    """Une `new_offer` par canal pour chaque offre vue après la création du canal."""
    channels = active_channels(conn, "notify_new_offer")
    if not channels:
        return 0
    count = 0
    for row in live_offers(conn, now):
        data = snapshot(row)
        for chan in channels:
            # Anti-inondation : rien de ce qui était connu à la création du canal.
            if row.first_seen_at <= chan.created_at or not channel_matches(chan, data):
                continue
            created = enqueue(
                conn,
                channel_id=chan.id,
                type="new_offer",
                dedup_key=f"new_offer:{row.id}",
                content=data,
                offer_id=row.id,
                now=now,
            )
            count += created is not None
    return count


def reminder_type(remaining: timedelta) -> str | None:
    """Fenêtre de rappel la plus précise pour une durée restante."""
    for low, high, kind in WINDOWS:
        if low < remaining <= high:
            return kind
    return None


def queue_reminders(conn, now: datetime) -> int:
    """Rappels J-3 / J-1 / H-6, une seule fois par fenêtre et par date de fin."""
    channels = active_channels(conn)
    if not channels:
        return 0
    count = 0
    for row in live_offers(conn, now):
        if row.ends_at is None:
            continue
        kind = reminder_type(row.ends_at - now)
        if kind is None:
            continue
        data = snapshot(row)
        for chan in channels:
            if not chan._mapping[f"notify_{kind}"] or not channel_matches(chan, data):
                continue
            created = enqueue(
                conn,
                channel_id=chan.id,
                type=kind,
                dedup_key=f"{kind}:{row.id}:{row.ends_at.isoformat()}",
                content=data,
                offer_id=row.id,
                now=now,
            )
            count += created is not None
    return count


def get_settings(conn) -> dict:
    """Réglages des notifications (table `settings`, clé `notifications`)."""
    stored = conn.scalar(select(settings.c.value).where(settings.c.key == SETTINGS_KEY))
    values = dict(DEFAULT_SETTINGS)
    if isinstance(stored, dict):
        for key, allowed in SETTINGS_RANGES.items():
            value = stored.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                if value in allowed:
                    values[key] = value
    return values


def put_settings(conn, values: dict, now: datetime) -> dict:
    """Valide puis enregistre les réglages ; lève ValueError si invalides."""
    merged = get_settings(conn)
    for key, value in values.items():
        allowed = SETTINGS_RANGES.get(key)
        if allowed is None:
            raise ValueError(f"Réglage inconnu : {key}")
        if not isinstance(value, int) or isinstance(value, bool) or value not in allowed:
            raise ValueError(f"Valeur invalide pour {key}")
        merged[key] = value
    statement = sqlite_insert(settings).values(
        key=SETTINGS_KEY, value=merged, updated_at=now
    )
    conn.execute(
        statement.on_conflict_do_update(
            index_elements=["key"], set_={"value": merged, "updated_at": now}
        )
    )
    return merged


def weekly_due(now_local_weekday: int, now_local_hour: int, settings: dict) -> bool:
    """Vrai le jour réglé (0 = lundi) à partir de l'heure réglée (heure locale)."""
    return (
        now_local_weekday == settings["weekly_summary_day"]
        and now_local_hour >= settings["weekly_summary_hour"]
    )


def queue_weekly_summary(conn, now: datetime, tz: tzinfo) -> int:
    """Résumé hebdomadaire par canal, dédupliqué par semaine ISO locale."""
    local = aware(now).astimezone(tz)
    if not weekly_due(local.weekday(), local.hour, get_settings(conn)):
        return 0
    channels = active_channels(conn, "notify_weekly_summary")
    if not channels:
        return 0
    year, week, _ = local.isocalendar()
    snapshots = [snapshot(row) for row in live_offers(conn, now)]
    count = 0
    for chan in channels:
        # Envoyé même vide : le formateur affiche alors « Aucune offre ».
        selected = [data for data in snapshots if channel_matches(chan, data)]
        created = enqueue(
            conn,
            channel_id=chan.id,
            type="weekly_summary",
            dedup_key=f"weekly:{year}-W{week:02d}",
            content={"offers": selected},
            now=now,
        )
        count += created is not None
    return count


def queue_current_offers(conn, channel_id: int, now: datetime) -> int | None:
    """Un seul message récapitulatif des offres en cours (None si canal inconnu)."""
    chan = channel(conn, channel_id)
    if chan is None:
        return None
    selected = [
        data
        for data in (snapshot(row) for row in live_offers(conn, now))
        if channel_matches(chan, data)
    ]
    return enqueue(
        conn,
        channel_id=channel_id,
        type="current_offers",
        dedup_key=f"current:{uuid4()}",
        content={"offers": selected},
        now=now,
    )


def queue_test(conn, channel_id: int, now: datetime) -> int:
    return enqueue(
        conn,
        channel_id=channel_id,
        type="test",
        dedup_key=f"test:{uuid4()}",
        content={},
        now=now,
    )


# --- Envoi -------------------------------------------------------------------


def due(conn, now: datetime, limit: int = 50) -> list:
    """Notifications à envoyer maintenant, les plus anciennes d'abord.

    Exclut les canaux désactivés, sauf pour les envois manuels (`test`,
    `current_offers`), et les canaux dont le webhook n'est pas encore chiffré.
    Chaque ligne porte aussi `channel_name` et `webhook_encrypted` (à déchiffrer
    par le worker, jamais à journaliser).
    """
    query = (
        select(
            notifications,
            notification_channels.c.name.label("channel_name"),
            notification_channels.c.webhook_encrypted,
        )
        .join(
            notification_channels,
            notification_channels.c.id == notifications.c.channel_id,
        )
        .where(
            notifications.c.status == "pending",
            notifications.c.next_attempt_at <= now,
            notification_channels.c.webhook_encrypted != "",
            or_(
                notification_channels.c.enabled,
                notifications.c.type.in_(MANUAL),
            ),
        )
        .order_by(notifications.c.next_attempt_at, notifications.c.id)
        .limit(limit)
    )
    return list(conn.execute(query))


def mark_sent(conn, ids: list[int], now: datetime) -> None:
    if not ids:
        return
    conn.execute(
        update(notifications)
        .where(notifications.c.id.in_(ids))
        .values(
            status="sent",
            attempts=notifications.c.attempts + 1,
            sent_at=now,
            updated_at=now,
            next_attempt_at=None,
            error=None,
        )
    )
    channel_ids = select(notifications.c.channel_id).where(
        notifications.c.id.in_(ids)
    )
    conn.execute(
        update(notification_channels)
        .where(notification_channels.c.id.in_(channel_ids))
        .values(last_sent_at=now)
    )


def mark_retry(
    conn,
    id: int,
    now: datetime,
    *,
    delay_seconds: float | None = None,
    error: str | None,
) -> str:
    """Échec temporaire : nouvel essai plus tard, ou `failed` après 5 tentatives.

    Le délai est le plus long entre le backoff exponentiel et `delay_seconds`
    (par exemple le `retry_after` d'une réponse 429 de Discord). Renvoie le
    nouveau statut (`pending` ou `failed`).
    """
    attempts = conn.scalar(
        select(notifications.c.attempts).where(notifications.c.id == id)
    )
    if attempts is None:
        raise LookupError(f"Notification inconnue : {id}")
    attempts += 1
    values = {"attempts": attempts, "error": clean_error(error), "updated_at": now}
    if attempts >= MAX_ATTEMPTS:
        values |= {"status": "failed", "next_attempt_at": None}
    else:
        delay = max(backoff_delay(attempts), delay_seconds or 0.0)
        values |= {"status": "pending", "next_attempt_at": now + timedelta(seconds=delay)}
    conn.execute(update(notifications).where(notifications.c.id == id).values(values))
    return values["status"]


def postpone(conn, ids: list[int], until: datetime) -> None:
    """Décale des envois sans compter de tentative (limite de débit globale)."""
    if ids:
        conn.execute(
            update(notifications)
            .where(notifications.c.id.in_(ids), notifications.c.status == "pending")
            .values(next_attempt_at=until)
        )


def mark_failed(conn, ids: list[int], error: str | None, now: datetime) -> None:
    """Échec définitif (webhook supprimé, requête refusée…)."""
    if not ids:
        return
    conn.execute(
        update(notifications)
        .where(notifications.c.id.in_(ids))
        .values(
            status="failed",
            attempts=notifications.c.attempts + 1,
            error=clean_error(error),
            updated_at=now,
            next_attempt_at=None,
        )
    )


def cancel_stale(conn, now: datetime) -> int:
    """Passe en `failed` les annonces et rappels en attente d'une offre disparue.

    À appeler juste avant l'envoi : une offre expirée, retirée du dernier scan
    réussi ou supprimée n'est plus annoncée. Les tentatives ne sont pas comptées.
    """
    pending = list(
        conn.execute(
            select(notifications.c.id, notifications.c.offer_id).where(
                notifications.c.status == "pending",
                notifications.c.type.in_(OFFER_BOUND),
            )
        )
    )
    if not pending:
        return 0
    live = {row.id for row in live_offers(conn, now)}
    stale = [row.id for row in pending if row.offer_id not in live]
    if stale:
        conn.execute(
            update(notifications)
            .where(notifications.c.id.in_(stale))
            .values(
                status="failed", error=STALE, updated_at=now, next_attempt_at=None
            )
        )
    return len(stale)


def purge(conn, before: datetime) -> int:
    """Supprime l'historique terminé (envoyé ou échoué) antérieur à `before`."""
    result = conn.execute(
        delete(notifications).where(
            notifications.c.status.in_(("sent", "failed")),
            notifications.c.created_at < before,
        )
    )
    return result.rowcount


# --- Historique --------------------------------------------------------------


def history(
    conn, page: int, page_size: int, channel_id: int | None = None
) -> tuple[list[dict], int]:
    """Historique paginé (page à partir de 1), du plus récent au plus ancien."""
    page = max(page, 1)
    page_size = max(page_size, 1)
    conditions = []
    if channel_id is not None:
        conditions.append(notifications.c.channel_id == channel_id)
    total = conn.scalar(
        select(func.count()).select_from(notifications).where(*conditions)
    )
    rows = conn.execute(
        select(
            notifications,
            notification_channels.c.name.label("channel_name"),
            offers.c.title.label("current_title"),
        )
        .join(
            notification_channels,
            notification_channels.c.id == notifications.c.channel_id,
        )
        .outerjoin(offers, offers.c.id == notifications.c.offer_id)
        .where(*conditions)
        .order_by(notifications.c.created_at.desc(), notifications.c.id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    items = []
    for row in rows:
        content = row.content if isinstance(row.content, dict) else {}
        grouped = content.get("offers")
        items.append(
            {
                "id": row.id,
                "channel_id": row.channel_id,
                "channel_name": row.channel_name,
                "type": row.type,
                "offer_id": row.offer_id,
                "offer_title": content.get("title") or row.current_title,
                "offers_count": len(grouped) if isinstance(grouped, list) else None,
                "status": row.status,
                "attempts": row.attempts,
                "error": row.error,
                "created_at": aware(row.created_at),
                "next_attempt_at": aware(row.next_attempt_at),
                "sent_at": aware(row.sent_at),
            }
        )
    return items, total
