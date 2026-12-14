import base64
import os
import secrets

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from zeroloot.crypto import (
    CryptoUnavailable,
    DecryptionError,
    SecretBox,
    encryption_available,
    load_master_key,
)

ENV = "ZEROLOOT_MASTER_KEY_FILE"
CONTEXT = {"purpose": "webhook", "ident": "42"}


def test_envelope():
    key = os.urandom(32)
    box = SecretBox(key)
    clear = "é" + secrets.token_urlsafe()
    tokens = [box.encrypt(clear, **CONTEXT) for _ in range(2)]
    assert tokens[0] != tokens[1]
    keys = set()
    nonces = set()
    for token in tokens:
        assert clear not in token and "=" not in token
        assert box.decrypt(token, **CONTEXT) == clear
        version, *parts = token.split(".")
        assert version == "v1"
        first, wrapped, second, data = [
            base64.urlsafe_b64decode(p + "==") for p in parts
        ]
        assert len(first) == len(second) == 12
        nonces.update((first, second))
        aad = b"zeroloot:v1\0webhook\x0042"
        dek = AESGCM(key).decrypt(first, wrapped, aad)
        assert len(dek) == 32
        keys.add(dek)
        assert AESGCM(dek).decrypt(second, data, aad) == clear.encode()
    assert len(keys) == 2 and len(nonces) == 4


def test_reject_tampering():
    box = SecretBox(os.urandom(32))
    token = box.encrypt(secrets.token_urlsafe(), **CONTEXT)
    for i in range(1, 5):
        parts = token.split(".")
        parts[i] = ("A" if parts[i][0] != "A" else "B") + parts[i][1:]
        with pytest.raises(DecryptionError):
            box.decrypt(".".join(parts), **CONTEXT)
    for bad in ["v2" + token[2:], token + "=", token + ".", token[:-5], "v1.!!!", ""]:
        with pytest.raises(DecryptionError):
            box.decrypt(bad, **CONTEXT)
    for field in CONTEXT:
        with pytest.raises(DecryptionError):
            box.decrypt(token, **(CONTEXT | {field: "other"}))
        with pytest.raises(ValueError):
            box.encrypt("", **(CONTEXT | {field: "\0"}))
    with pytest.raises(DecryptionError):
        SecretBox(os.urandom(32)).decrypt(token, **CONTEXT)
    with pytest.raises(ValueError):
        SecretBox(os.urandom(16))


def test_file(tmp_path, monkeypatch):
    path = tmp_path / "key"
    monkeypatch.delenv(ENV, raising=False)
    assert not encryption_available()
    with pytest.raises(CryptoUnavailable, match=ENV):
        load_master_key()
    monkeypatch.setenv(ENV, str(path))
    for content in [
        None,
        b"!!!",
        base64.b64encode(os.urandom(31)),
        base64.b64encode(os.urandom(33)),
        base64.b64encode(os.urandom(32)) + 84 * b" ",
    ]:
        if content is not None:
            path.write_bytes(content)
        assert not encryption_available()
        with pytest.raises(CryptoUnavailable, match=ENV):
            SecretBox.from_env()
    key = os.urandom(32)
    path.write_bytes(base64.b64encode(key) + b"\n")
    assert encryption_available()
    assert load_master_key(str(path)) == key
    token = SecretBox.from_env().encrypt("", **CONTEXT)
    path.write_bytes(base64.b64encode(os.urandom(32)))
    with pytest.raises(DecryptionError):
        SecretBox.from_env().decrypt(token, **CONTEXT)


def test_no_leak():
    key = os.urandom(32)
    box = SecretBox(key)
    assert key.hex() not in repr(box)
    assert base64.b64encode(key).decode() not in repr(box)
    clear = secrets.token_urlsafe()
    with pytest.raises(ValueError) as info:
        box.encrypt(clear + "\ud800", **CONTEXT)
    exc = info.value
    assert exc.__context__ is None and exc.__cause__ is None
    assert clear not in str(exc) and clear not in repr(exc.args)
    token = box.encrypt(clear, **CONTEXT)
    parts = token.split(".")
    parts[4] = ("A" if parts[4][0] != "A" else "B") + parts[4][1:]
    with pytest.raises(DecryptionError) as info:
        box.decrypt(".".join(parts), **CONTEXT)
    exc = info.value
    assert exc.__context__ is None and exc.__cause__ is None
    frame = exc.__traceback__
    while frame is not None:
        assert "dek" not in frame.tb_frame.f_locals
        frame = frame.tb_next
    with pytest.raises(DecryptionError):
        box.decrypt(token + ".AAAA", **CONTEXT)
