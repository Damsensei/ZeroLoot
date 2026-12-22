"""Comptes de plateforme et vérification de possession (API Steam officielle).

Règles (D009) :
- `owned` si l'appid de l'offre figure dans la bibliothèque renvoyée ;
- `not_owned` seulement si la bibliothèque est lisible (`ok`), l'appid absent
  ET l'offre est un jeu : GetOwnedGames ne liste pas les DLC ;
- sinon `unknown` (bibliothèque privée ou vide, DLC, identifiant non numérique) ;
- un compte en erreur (clé refusée, Steam injoignable, clé illisible) garde ses
  statuts précédents.

La clé Web API n'est déchiffrée qu'au moment de l'appel ; ni elle, ni le
SteamID, ni la réponse de Steam n'apparaissent dans les journaux, les messages
enregistrés ou les réponses de l'API. Seuls les messages fermés de
`steam_api.OwnedGamesResult` et `UNREADABLE` sont enregistrés.

La découverte ne dépend jamais de cette vérification : le planificateur
l'appelle après les connecteurs, exceptions attrapées.
"""

import asyncio
import logging
from datetime import datetime

from sqlalchemy import and_, delete, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .crypto import CryptoUnavailable, DecryptionError, SecretBox
from .steam_api import OwnedGamesResult, SteamApiClient
from .store import aware, last_ok_scans, offer_status
from .tables import (
    account_ownership,
    offer_marks,
    offers,
    platform_accounts,
    platforms,
    settings,
)

log = logging.getLogger("zeroloot.ownership")

PURPOSE = "platform_account"
PLATFORMS = ("steam",)
STATUSES = ("owned", "not_owned", "unknown")
UNREADABLE = "Clé illisible : ressaisissez-la"
UNEXPECTED = OwnedGamesResult("error", frozenset(), "Steam injoignable")
MESSAGES = {
    "ok": "Bibliothèque Steam consultée",
    "private": "Bibliothèque privée ou vide : possession inconnue",
    "invalid_key": "Clé Web API refusée par Steam",
}

SETTINGS_KEY = "ownership"
DEFAULT_SETTINGS = {"notify_skip_owned": True}


def account_box() -> SecretBox:
    """Coffre de chiffrement des clés de compte ; lève CryptoUnavailable sans clé."""
    return SecretBox.from_env()


def encrypt_secret(value: str, account_id: int) -> str:
    return account_box().encrypt(value, purpose=PURPOSE, ident=str(account_id))


def decrypt_secret(row) -> str | None:
    """Clé en clair, ou None si chiffrement indisponible ou jeton illisible."""
    try:
        return account_box().decrypt(row.secret, purpose=PURPOSE, ident=str(row.id))
    except (CryptoUnavailable, DecryptionError):
        return None


# --- Réglages ----------------------------------------------------------------


def get_settings(conn) -> dict:
    stored = conn.scalar(select(settings.c.value).where(settings.c.key == SETTINGS_KEY))
    values = dict(DEFAULT_SETTINGS)
    if isinstance(stored, dict) and isinstance(stored.get("notify_skip_owned"), bool):
        values["notify_skip_owned"] = stored["notify_skip_owned"]
    return values


def put_settings(conn, values: dict, now: datetime) -> dict:
    merged = get_settings(conn)
    for key, value in values.items():
        if key not in DEFAULT_SETTINGS or not isinstance(value, bool):
            raise ValueError("Réglage invalide")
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


# --- Règles ------------------------------------------------------------------


def classify(result: OwnedGamesResult, external_id: str, kind: str) -> str:
    if result.status != "ok" or len(external_id) > 10:
        return "unknown"
    appid = int(external_id) if external_id.isascii() and external_id.isdigit() else 0
    if not 0 < appid < 2**32:
        return "unknown"
    if appid in result.appids:
        return "owned"
    if kind == "game":
        return "not_owned"
    return "unknown"


def account_state(result: OwnedGamesResult) -> str:
    return {"ok": "ok", "private": "unknown"}.get(result.status, "error")


def checkable_offers(conn, now: datetime, platform: str) -> list:
    """Offres actives ou à venir de la plateforme (même notion que /offers)."""
    last_ok = last_ok_scans(conn).get(platform)
    rows = conn.execute(
        select(
            offers.c.id,
            offers.c.external_id,
            offers.c.kind,
            offers.c.starts_at,
            offers.c.ends_at,
            offers.c.last_seen_at,
        )
        .join(platforms, platforms.c.id == offers.c.platform_id)
        .where(platforms.c.slug == platform)
    )
    return [row for row in rows if offer_status(row, now, last_ok) != "expired"]


def owned_by_all(conn) -> set[int]:
    """Offres possédées par TOUS les comptes activés de leur plateforme.

    Une plateforme sans compte activé, ou un compte sans statut `owned` pour
    l'offre (not_owned, unknown, absent), rend l'offre notifiable.
    """
    accounts: dict[str, set[int]] = {}
    for row in conn.execute(
        select(platform_accounts.c.id, platform_accounts.c.platform).where(
            platform_accounts.c.enabled
        )
    ):
        accounts.setdefault(row.platform, set()).add(row.id)
    if not accounts:
        return set()
    owners: dict[int, set[int]] = {}
    rows = conn.execute(
        select(
            account_ownership.c.offer_id,
            account_ownership.c.account_id,
            platforms.c.slug,
        )
        .join(offers, offers.c.id == account_ownership.c.offer_id)
        .join(platforms, platforms.c.id == offers.c.platform_id)
        .where(account_ownership.c.status == "owned")
    )
    slugs: dict[int, str] = {}
    for row in rows:
        owners.setdefault(row.offer_id, set()).add(row.account_id)
        slugs[row.offer_id] = row.slug
    return {
        offer_id
        for offer_id, owned in owners.items()
        if accounts.get(slugs[offer_id]) and accounts[slugs[offer_id]] <= owned
    }


def skipped_offers(conn) -> set[int]:
    """Offres à ne pas notifier.

    Toujours les offres marquées à la main (D011) ; en plus, si le réglage
    `notify_skip_owned` est actif, celles possédées par tous les comptes.
    """
    marked = set(offer_marks_by_id(conn))
    if not get_settings(conn)["notify_skip_owned"]:
        return marked
    return marked | owned_by_all(conn)


# --- Marquage manuel (D011) ---------------------------------------------------

MARKS = ("owned", "ignored")


def offer_marks_by_id(conn) -> dict[int, str]:
    return {
        row.offer_id: row.mark
        for row in conn.execute(select(offer_marks.c.offer_id, offer_marks.c.mark))
    }


def set_mark(conn, offer_id: int, mark: str | None, now: datetime) -> None:
    """Pose (`owned` | `ignored`) ou retire (`None`) le marquage d'une offre."""
    if mark is None:
        conn.execute(delete(offer_marks).where(offer_marks.c.offer_id == offer_id))
        return
    if mark not in MARKS:
        raise ValueError("Marquage invalide")
    values = {"mark": mark, "marked_at": now}
    statement = sqlite_insert(offer_marks).values(offer_id=offer_id, **values)
    conn.execute(
        statement.on_conflict_do_update(index_elements=["offer_id"], set_=values)
    )


def offer_ownership(conn) -> dict[int, list[dict]]:
    """Statuts par offre pour l'API (`account_ownership`)."""
    rows = conn.execute(
        select(
            account_ownership.c.offer_id,
            account_ownership.c.account_id,
            account_ownership.c.status,
            account_ownership.c.checked_at,
            platform_accounts.c.label,
        )
        .join(
            platform_accounts,
            platform_accounts.c.id == account_ownership.c.account_id,
        )
        .where(platform_accounts.c.enabled)
        .order_by(account_ownership.c.account_id)
    )
    result: dict[int, list[dict]] = {}
    for row in rows:
        result.setdefault(row.offer_id, []).append(
            {
                "account_id": row.account_id,
                "account_label": row.label,
                "status": row.status,
                "checked_at": aware(row.checked_at),
            }
        )
    return result


# --- Vérification ------------------------------------------------------------


def ownership_lock(state) -> asyncio.Lock:
    lock = getattr(state, "ownership_lock", None)
    if lock is None:
        lock = state.ownership_lock = asyncio.Lock()
    return lock


def steam_client(state):
    client = getattr(state, "steam_client", None)
    if client is None:
        client = state.steam_client = SteamApiClient()
    return client


def load_accounts(conn, account_ids=None) -> list:
    query = select(platform_accounts).where(
        platform_accounts.c.enabled, platform_accounts.c.platform.in_(PLATFORMS)
    )
    if account_ids is not None:
        query = query.where(platform_accounts.c.id.in_(list(account_ids)))
    return list(conn.execute(query.order_by(platform_accounts.c.id)))


def record(conn, account, result: OwnedGamesResult | None, now: datetime) -> bool:
    """Enregistre le résultat d'un compte ; False si le compte a changé entre-temps.

    `result` à None signifie clé illisible. Le compte n'est mis à jour que si
    son identifiant public et son secret n'ont pas changé pendant l'appel.
    """
    if result is None:
        state, message = "error", UNREADABLE
    else:
        state = account_state(result)
        message = MESSAGES.get(result.status, UNEXPECTED.message)
        if result.status == "error" and result.message in (
            "Réponse Steam invalide",
            "Limite de requêtes Steam atteinte",
            "SteamID64 invalide",
        ):
            message = result.message
    updated = conn.execute(
        update(platform_accounts)
        .where(
            and_(
                platform_accounts.c.id == account.id,
                platform_accounts.c.enabled,
                platform_accounts.c.public_id == account.public_id,
                platform_accounts.c.secret == account.secret,
            )
        )
        .values(state=state, message=message, last_checked_at=now)
    ).rowcount
    if not updated or result is None or state == "error":
        return bool(updated)
    for row in checkable_offers(conn, now, account.platform):
        values = {
            "external_id": row.external_id,
            "status": classify(result, row.external_id, row.kind),
            "checked_at": now,
        }
        statement = sqlite_insert(account_ownership).values(
            account_id=account.id, offer_id=row.id, **values
        )
        conn.execute(
            statement.on_conflict_do_update(
                index_elements=["account_id", "offer_id"], set_=values
            )
        )
    return True


async def check_account(state, account) -> None:
    key = decrypt_secret(account)
    result = None
    if key is not None:
        try:
            result = await asyncio.to_thread(
                steam_client(state).get_owned_games, key, account.public_id
            )
        except Exception as exc:  # noqa: BLE001 - client injecté défaillant
            log.error("Possession, compte %d : %s", account.id, type(exc).__name__)
            result = UNEXPECTED
        if not isinstance(result, OwnedGamesResult):
            result = UNEXPECTED
    del key
    with state.db.begin() as conn:
        record(conn, account, result, state.clock())
    outcome = "clé illisible" if result is None else account_state(result)
    log.info("Possession, compte %d : %s", account.id, outcome)


async def check_accounts(state, account_ids=None) -> int:
    """Vérifie les comptes Steam activés (tous, ou `account_ids`).

    Un seul passage à la fois (verrou) ; renvoie le nombre de comptes traités.
    """
    async with ownership_lock(state):
        with state.db.connect() as conn:
            ids = [row.id for row in load_accounts(conn, account_ids)]
        count = 0
        for account_id in ids:
            try:
                # Un autre compte peut avoir changé pendant l'appel précédent.
                with state.db.connect() as conn:
                    current = load_accounts(conn, [account_id])
                if not current:
                    continue
                account = current[0]
                count += 1
                await check_account(state, account)
            except Exception as exc:  # noqa: BLE001 - isolement par compte
                log.error("Possession, compte %d : %s", account_id, type(exc).__name__)
        return count


async def check_accounts_safely(state, account_ids=None) -> None:
    try:
        await check_accounts(state, account_ids)
    except Exception as exc:  # noqa: BLE001
        log.error("Vérification de possession : %s", type(exc).__name__)


def forget(conn, account_id: int) -> None:
    """Efface les statuts d'un compte (changement de SteamID)."""
    conn.execute(
        delete(account_ownership).where(account_ownership.c.account_id == account_id)
    )
