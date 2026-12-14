import base64
import logging
import math
import os
from datetime import UTC, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

log = logging.getLogger("zeroloot.config")


def valid_key() -> bool:
    path = os.getenv("ZEROLOOT_MASTER_KEY_FILE")
    if not path:
        return False
    try:
        with Path(path).open("rb") as stream:
            encoded = stream.read(128)
        return (
            len(encoded) < 128
            and len(base64.b64decode(encoded.strip(), validate=True)) == 32
        )
    except (OSError, ValueError):
        return False


MIN_INTERVAL_HOURS = 0.25
MAX_INTERVAL_HOURS = 24 * 365


def scan_interval(raw: str) -> float:
    """Intervalle de scan en heures : 0 (désactivé) ou entre 0,25 et 8760."""
    try:
        hours = float(raw.strip())
    except ValueError:
        hours = math.nan
    if hours == 0 or MIN_INTERVAL_HOURS <= hours <= MAX_INTERVAL_HOURS:
        return hours
    raise ValueError(
        "ZEROLOOT_SCAN_INTERVAL_HOURS invalide : nombre d'heures attendu, "
        f"0 (désactivé) ou entre {MIN_INTERVAL_HOURS} et {MAX_INTERVAL_HOURS}"
    )


MAX_NOTIFY_INTERVAL = 3600
MIN_NOTIFY_INTERVAL = 5
DEFAULT_TIMEZONE = "Europe/Paris"


def notify_interval(raw: str) -> int:
    """Période du worker de notifications en secondes : 0 (désactivé) ou 5 à 3600."""
    try:
        seconds = int(raw.strip())
    except ValueError:
        seconds = -1
    if seconds == 0 or MIN_NOTIFY_INTERVAL <= seconds <= MAX_NOTIFY_INTERVAL:
        return seconds
    raise ValueError(
        "ZEROLOOT_NOTIFY_INTERVAL_SECONDS invalide : nombre entier de secondes "
        f"attendu, 0 (désactivé) ou entre {MIN_NOTIFY_INTERVAL} et {MAX_NOTIFY_INTERVAL}"
    )


def timezone(name: str) -> tuple[tzinfo, str]:
    """Fuseau IANA ; repli sur UTC (avec avertissement) s'il est introuvable."""
    name = name.strip() or DEFAULT_TIMEZONE
    if name.upper() == "UTC":
        return UTC, "UTC"
    try:
        return ZoneInfo(name), name
    except (ZoneInfoNotFoundError, ValueError, OSError):
        log.warning("Fuseau horaire introuvable, repli sur UTC")
        return UTC, "UTC"


class Settings:
    def __init__(self):
        self.data = Path(os.getenv("ZEROLOOT_DATA_DIR", "./data")).resolve()
        static = os.getenv("ZEROLOOT_STATIC_DIR")
        self.static = Path(static).resolve() if static else None
        self.key_valid = valid_key()
        secure = os.getenv("ZEROLOOT_COOKIE_SECURE", "false").lower()
        if secure not in {"true", "false", "1", "0"}:
            raise ValueError("ZEROLOOT_COOKIE_SECURE invalide")
        self.secure = secure in {"true", "1"}
        self.scan_interval_hours = scan_interval(
            os.getenv("ZEROLOOT_SCAN_INTERVAL_HOURS", "6")
        )
        self.notify_interval_seconds = notify_interval(
            os.getenv("ZEROLOOT_NOTIFY_INTERVAL_SECONDS", "60")
        )
        # Fuseau effectif (résumé hebdomadaire, dates des messages Discord).
        self.timezone, self.timezone_name = timezone(os.getenv("TZ", DEFAULT_TIMEZONE))
        level = os.getenv("ZEROLOOT_LOG_LEVEL", "INFO").upper()
        logging.getLogger("zeroloot").setLevel(level)
        logging.getLogger("uvicorn.error").setLevel(level)
        logging.getLogger("uvicorn.access").disabled = True
