import base64
import logging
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
        level = os.getenv("ZEROLOOT_LOG_LEVEL", "INFO").upper()
        logging.getLogger("zeroloot").setLevel(level)
        logging.getLogger("uvicorn.error").setLevel(level)
        logging.getLogger("uvicorn.access").disabled = True
