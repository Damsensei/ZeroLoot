import base64
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class CryptoUnavailable(RuntimeError):
    """La clé maîtresse est absente, illisible ou invalide."""


class DecryptionError(Exception):
    """L'enveloppe ne peut pas être authentifiée ou décodée."""


def load_master_key(path: str | None = None) -> bytes:
    if path is None:
        path = os.getenv("ZEROLOOT_MASTER_KEY_FILE")
    if path:
        try:
            with Path(path).open("rb") as stream:
                encoded = stream.read(128)
            if len(encoded) < 128:
                key = base64.b64decode(encoded.strip(), validate=True)
                if len(key) == 32:
                    return key
        except (OSError, ValueError):
            pass
    raise CryptoUnavailable(
        "Chiffrement indisponible : clé maîtresse absente ou invalide (ZEROLOOT_MASTER_KEY_FILE)"
    )


def encryption_available() -> bool:
    try:
        load_master_key()
    except CryptoUnavailable:
        return False
    return True


def _aad(purpose: str, ident: str) -> bytes:
    if "\0" in purpose or "\0" in ident:
        raise ValueError("Contexte de chiffrement invalide")
    return b"zeroloot:v1\0" + purpose.encode() + b"\0" + ident.encode()


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _decode(segment: str) -> bytes:
    data = base64.b64decode(
        segment + "=" * (-len(segment) % 4), altchars=b"-_", validate=True
    )
    if _encode(data) != segment:
        raise ValueError
    return data


class SecretBox:
    def __init__(self, kek: bytes):
        if not isinstance(kek, bytes) or len(kek) != 32:
            raise ValueError("Clé maîtresse de 32 octets requise")
        self._kek = AESGCM(kek)

    @classmethod
    def from_env(cls) -> "SecretBox":
        return cls(load_master_key())

    def __repr__(self) -> str:
        return "SecretBox(<clé masquée>)"

    def encrypt(self, plaintext: str, *, purpose: str, ident: str) -> str:
        aad = _aad(purpose, ident)
        try:
            data = plaintext.encode()
        except (AttributeError, UnicodeEncodeError):
            # UnicodeEncodeError.object contiendrait le clair : ne pas le chaîner.
            data = None
        if data is None:
            raise ValueError("Secret non encodable en UTF-8")
        dek = os.urandom(32)
        wrap_nonce = os.urandom(12)
        data_nonce = os.urandom(12)
        while data_nonce == wrap_nonce:
            data_nonce = os.urandom(12)
        wrapped = self._kek.encrypt(wrap_nonce, dek, aad)
        ciphertext = AESGCM(dek).encrypt(data_nonce, data, aad)
        return "v1." + ".".join(
            map(_encode, (wrap_nonce, wrapped, data_nonce, ciphertext))
        )

    def _open(self, token: str, aad: bytes) -> str:
        if not isinstance(token, str) or not token.startswith("v1."):
            raise ValueError
        segments = token[3:].split(".")
        if len(segments) != 4:
            raise ValueError
        wrap_nonce, wrapped, data_nonce, ciphertext = map(_decode, segments)
        if len(wrap_nonce) != 12 or len(data_nonce) != 12 or len(wrapped) != 48:
            raise ValueError
        dek = self._kek.decrypt(wrap_nonce, wrapped, aad)
        return AESGCM(dek).decrypt(data_nonce, ciphertext, aad).decode()

    def decrypt(self, token: str, *, purpose: str, ident: str) -> str:
        # Le travail se fait dans _open : l'erreur levée ici n'a ni chaînage ni
        # cadre de pile contenant la DEK ou le clair (outils qui capturent les locals).
        try:
            aad = _aad(purpose, ident)
            return self._open(token, aad)
        except (ValueError, InvalidTag, OverflowError):
            pass
        raise DecryptionError("Déchiffrement impossible")
