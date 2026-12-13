import base64
import logging
import math
import os
from pathlib import Path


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
        level = os.getenv("ZEROLOOT_LOG_LEVEL", "INFO").upper()
        logging.getLogger("zeroloot").setLevel(level)
        logging.getLogger("uvicorn.error").setLevel(level)
        logging.getLogger("uvicorn.access").disabled = True
