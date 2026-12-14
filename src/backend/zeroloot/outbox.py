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
- réglage `notify_skip_owned` (clé `ownership`, actif par défaut) : annonces et
  rappels ignorent une offre possédée par tous les comptes activés de sa
  plateforme ; envoi manuel et résumé hebdomadaire inchangés (D009) ;
- la déduplication repose sur la contrainte UNIQUE (channel_id, dedup_key) ;
  `purge` ne supprime donc jamais la clé d'une offre qui peut encore être
  annoncée ;
- un seul consommateur : `reserve` passe atomiquement les lignes dues en
  `sending` ; seules les lignes réservées peuvent être marquées envoyées ou en
  échec ; `recover` remet en `pending` les réservations orphelines (démarrage) ;
- les erreurs persistées viennent exclusivement de la liste fermée `ERRORS`
  (jamais d'exception brute ni de texte externe : le webhook est un secret).
"""

from datetime import datetime, timedelta, tzinfo
from uuid import uuid4

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .ownership import skipped_offers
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

# Seuls messages d'erreur pouvant être enregistrés (et renvoyés par l'API).
ERRORS = {
    "rate_limited": "Limite de débit Discord (429)",
    "rejected": "Discord a refusé le webhook",
    "server": "Erreur du serveur Discord",
    "network": "Erreur réseau",
    "timeout": "Délai dépassé",
    "send": "Erreur d'envoi Discord",
    "invalid_url": "URL de webhook Discord invalide",
    "key_unavailable": "Clé maîtresse indisponible",
    "unreadable": "Webhook illisible",
    "stale": "Offre plus disponible",
    "ends_changed": "Date de fin modifiée",
    "format": "Message impossible à mettre en forme",
    "internal": "Erreur interne",
}

# (borne basse exclue, borne haute incluse, type, préférence du canal)
WINDOWS = (
    (timedelta(0), timedelta(hours=6), "reminder_6h"),
    (timedelta(hours=6), timedelta(hours=24), "reminder_1d"),
    (timedelta(hours=24), timedelta(hours=72), "reminder_3d"),
)

SETTINGS_KEY = "notifications"
DEFAULT_SETTINGS = {"weekly_summary_day": 0, "weekly_summary_hour": 9}
SETTINGS_RANGES = {"weekly_summary_day": range(7), "weekly_summary_hour": range(24)}

# --- Aides -------------------------------------------------------------------


def error_message(code: str | None, status: int | None = None) -> str | None:
    """Message d'erreur fermé ; un code inconnu donne « Erreur interne ».

    Seul un code HTTP entier peut compléter le message (aucun texte externe).
    """
    if code is None:
        return None
    message = ERRORS.get(code, ERRORS["internal"])
    valid_status = isinstance(status, int) and not isinstance(status, bool)
    if valid_status and 100 <= status < 600:
        message = f"{message} ({status})"
    return message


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
    skipped = skipped_offers(conn)
    for row in live_offers(conn, now):
        # Possédée par tous les comptes de la plateforme : pas d'annonce (D009).
        if row.id in skipped:
            continue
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
    skipped = skipped_offers(conn)
    for row in live_offers(conn, now):
        if row.ends_at is None or row.id in skipped:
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
            integer = isinstance(value, int) and not isinstance(value, bool)
            if integer and value in allowed:
                values[key] = value
    return values


def put_settings(conn, values: dict, now: datetime) -> dict:
    """Valide puis enregistre les réglages ; lève ValueError si invalides."""
    merged = get_settings(conn)
    for key, value in values.items():
        allowed = SETTINGS_RANGES.get(key)
        if allowed is None:
            raise ValueError(f"Réglage inconnu : {key}")
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value not in allowed
        ):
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


def queue_current_offers(
    conn, channel_id: int, now: datetime
) -> tuple[int, int] | None:
    """Une seule notification récapitulative des offres en cours.

    Renvoie (id de la notification, nombre d'offres), ou None si canal inconnu.
    """
    chan = channel(conn, channel_id)
    if chan is None:
        return None
    selected = [
        data
        for data in (snapshot(row) for row in live_offers(conn, now))
        if channel_matches(chan, data)
    ]
    notification_id = enqueue(
        conn,
        channel_id=channel_id,
        type="current_offers",
        dedup_key=f"current:{uuid4()}",
        content={"offers": selected},
        now=now,
    )
    return notification_id, len(selected)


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
    """Notifications `pending` à envoyer maintenant, les plus anciennes d'abord.

    Lecture seule. Exclut les canaux désactivés, sauf pour les envois manuels
    (`test`, `current_offers`), et les canaux dont le webhook n'est pas encore
    chiffré.
    """
    query = (
        select(notifications.c.id)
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
    return list(conn.scalars(query))


def reserve(conn, now: datetime, limit: int = 50) -> list:
    """Réserve atomiquement les notifications dues (`pending` → `sending`).

    L'UPDATE est conditionné à `status = 'pending'` : deux consommateurs ne
    peuvent pas réserver la même ligne. Chaque ligne renvoyée porte aussi
    `channel_name` et `webhook_encrypted` (à déchiffrer par le worker, jamais à
    journaliser).
    """
    candidates = due(conn, now, limit)
    if not candidates:
        return []
    reserved = list(
        conn.scalars(
            update(notifications)
            .where(
                notifications.c.id.in_(candidates),
                notifications.c.status == "pending",
            )
            .values(status="sending", updated_at=now)
            .returning(notifications.c.id)
        )
    )
    if not reserved:
        return []
    return list(
        conn.execute(
            select(
                notifications,
                notification_channels.c.name.label("channel_name"),
                notification_channels.c.webhook_encrypted,
            )
            .join(
                notification_channels,
                notification_channels.c.id == notifications.c.channel_id,
            )
            .where(notifications.c.id.in_(reserved))
            .order_by(notifications.c.next_attempt_at, notifications.c.id)
        )
    )


def recover(conn, now: datetime) -> int:
    """Remet en `pending` les réservations orphelines (arrêt pendant un envoi)."""
    result = conn.execute(
        update(notifications)
        .where(notifications.c.status == "sending")
        .values(status="pending", next_attempt_at=now, updated_at=now)
    )
    return result.rowcount


def _reserved(ids: list[int]):
    return notifications.c.id.in_(ids), notifications.c.status == "sending"


def mark_sent(conn, ids: list[int], now: datetime) -> None:
    if not ids:
        return
    sent = list(
        conn.scalars(
            update(notifications)
            .where(*_reserved(ids))
            .values(
                status="sent",
                attempts=notifications.c.attempts + 1,
                sent_at=now,
                updated_at=now,
                next_attempt_at=None,
                error=None,
            )
            .returning(notifications.c.channel_id)
        )
    )
    if sent:
        conn.execute(
            update(notification_channels)
            .where(notification_channels.c.id.in_(set(sent)))
            .values(last_sent_at=now)
        )


def mark_retry(
    conn,
    id: int,
    now: datetime,
    *,
    code: str,
    status: int | None = None,
    delay_seconds: float | None = None,
) -> str | None:
    """Échec temporaire : nouvel essai plus tard, ou `failed` après 5 tentatives.

    Le délai est le plus long entre le backoff exponentiel et `delay_seconds`
    (par exemple le `retry_after` d'une réponse 429 de Discord). Renvoie le
    nouveau statut (`pending` ou `failed`), ou None si la ligne n'est pas
    réservée.
    """
    attempts = conn.scalar(select(notifications.c.attempts).where(*_reserved([id])))
    if attempts is None:
        return None
    attempts += 1
    values = {
        "attempts": attempts,
        "error": error_message(code, status),
        "updated_at": now,
    }
    if attempts >= MAX_ATTEMPTS:
        values |= {"status": "failed", "next_attempt_at": None}
    else:
        delay = max(backoff_delay(attempts), delay_seconds or 0.0)
        values |= {
            "status": "pending",
            "next_attempt_at": now + timedelta(seconds=delay),
        }
    conn.execute(update(notifications).where(*_reserved([id])).values(values))
    return values["status"]


def mark_failed(
    conn,
    ids: list[int],
    code: str,
    now: datetime,
    status: int | None = None,
    *,
    attempted: bool = True,
) -> None:
    """Échec définitif (webhook supprimé, requête refusée, webhook illisible…)."""
    if not ids:
        return
    conn.execute(
        update(notifications)
        .where(*_reserved(ids))
        .values(
            status="failed",
            attempts=notifications.c.attempts + int(attempted),
            error=error_message(code, status),
            updated_at=now,
            next_attempt_at=None,
        )
    )


def release(
    conn, ids: list[int], until: datetime, now: datetime, code: str | None = None
) -> None:
    """Rend des lignes réservées sans compter de tentative (débit, clé absente)."""
    if not ids:
        return
    values = {"status": "pending", "next_attempt_at": until, "updated_at": now}
    if code is not None:
        values["error"] = error_message(code)
    conn.execute(update(notifications).where(*_reserved(ids)).values(values))


def mark_progress(conn, id: int, parts: int, now: datetime) -> None:
    """Mémorise le nombre de messages déjà acceptés d'une notification multiple.

    Un nouvel essai reprend après ces messages : rien n'est envoyé deux fois.
    """
    content = conn.scalar(select(notifications.c.content).where(*_reserved([id])))
    if isinstance(content, dict):
        conn.execute(
            update(notifications)
            .where(*_reserved([id]))
            .values(content={**content, "sent_parts": parts}, updated_at=now)
        )


def reminder_error(conn, row, now: datetime) -> str | None:
    """Revérifie un rappel réservé après les autres envois du lot."""
    offer = conn.execute(
        select(offers, platforms.c.slug.label("platform_slug"))
        .join(platforms, platforms.c.id == offers.c.platform_id)
        .where(offers.c.id == row.offer_id)
    ).one_or_none()
    if offer is None or not is_live(
        offer, now, last_ok_scans(conn).get(offer.platform_slug)
    ):
        return "stale"
    end = aware(offer.ends_at)
    if row.content.get("ends_at") != (end.isoformat() if end else None):
        return "ends_changed"
    return None


def _fail_pending(conn, ids: list[int], code: str, now: datetime) -> None:
    if ids:
        conn.execute(
            update(notifications)
            .where(notifications.c.id.in_(ids), notifications.c.status == "pending")
            .values(
                status="failed",
                error=error_message(code),
                updated_at=now,
                next_attempt_at=None,
            )
        )


def cancel_stale(conn, now: datetime) -> int:
    """Annule (`failed`) les annonces et rappels en attente devenus caducs.

    - offre expirée, absente du dernier scan réussi ou supprimée : « Offre plus
      disponible » ;
    - rappel dont la date de fin mémorisée diffère de la date de fin actuelle de
      l'offre : « Date de fin modifiée » (un nouveau rappel sera calculé).
    À appeler juste avant l'envoi. Les tentatives ne sont pas comptées.
    """
    pending = list(
        conn.execute(
            select(
                notifications.c.id,
                notifications.c.type,
                notifications.c.offer_id,
                notifications.c.content,
            ).where(
                notifications.c.status == "pending",
                notifications.c.type.in_(OFFER_BOUND),
            )
        )
    )
    if not pending:
        return 0
    live = {row.id: row for row in live_offers(conn, now)}
    stale, changed = [], []
    for row in pending:
        offer = live.get(row.offer_id)
        if offer is None:
            stale.append(row.id)
        elif row.type in REMINDERS:
            content = row.content if isinstance(row.content, dict) else {}
            if content.get("ends_at") != snapshot(offer)["ends_at"]:
                changed.append(row.id)
    _fail_pending(conn, stale, "stale", now)
    _fail_pending(conn, changed, "ends_changed", now)
    return len(stale) + len(changed)


def purge(conn, before: datetime) -> int:
    """Supprime l'historique terminé (envoyé ou échoué) antérieur à `before`.

    Les annonces et rappels liés à une offre servent aussi de clés de
    déduplication tant que l'offre existe : un scan peut repousser sa date de fin.
    """
    result = conn.execute(
        delete(notifications).where(
            notifications.c.status.in_(("sent", "failed")),
            notifications.c.created_at < before,
            or_(
                notifications.c.type.not_in(OFFER_BOUND),
                notifications.c.offer_id.is_(None),
            ),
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
        items.append(
            {
                "id": row.id,
                "channel_id": row.channel_id,
                "channel_name": row.channel_name,
                "type": row.type,
                "offer_id": row.offer_id,
                "offer_title": content.get("title") or row.current_title,
                # `sending` est un état interne : exposé comme `pending`.
                "status": "pending" if row.status == "sending" else row.status,
                "attempts": row.attempts,
                "error": row.error,
                "created_at": aware(row.created_at),
                "next_attempt_at": aware(row.next_attempt_at),
                "sent_at": aware(row.sent_at),
            }
        )
    return items, total
