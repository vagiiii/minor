"""Offline recovery escrow for the active AES-256 evidence key.

The escrow bundle is encrypted with a passphrase-derived scrypt key and AES-256-GCM.
Keep the bundle and passphrase in separate access-controlled locations. This file is
not a remote KMS, and a recovery drill must be performed before production use.
"""
import base64
import json
import os
import secrets
from datetime import datetime, timezone

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

VERSION = 1
N, R, P = 2**15, 8, 1


def _derive(passphrase, salt):
    if not isinstance(passphrase, str) or len(passphrase) < 16 or len(passphrase) > 4096:
        raise ValueError("Escrow passphrase must contain at least 16 characters.")
    return Scrypt(salt=salt, length=32, n=N, r=R, p=P).derive(passphrase.encode("utf-8"))


def create_bundle(raw_key, key_id, passphrase):
    if not isinstance(raw_key, bytes) or len(raw_key) != 32:
        raise ValueError("Only a 32-byte AES-256 evidence key can be escrowed.")
    if not isinstance(key_id, str) or not key_id.strip() or len(key_id) > 100:
        raise ValueError("A non-empty key identifier of at most 100 characters is required.")
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    wrapping_key = _derive(passphrase, salt)
    aad = ("TRACE-DF-KEY-ESCROW:" + str(VERSION) + ":" + key_id).encode("utf-8")
    ciphertext = AESGCM(wrapping_key).encrypt(nonce, raw_key, aad)
    return {
        "format": "TRACE-DF-KEY-ESCROW", "version": VERSION,
        "key_id": key_id, "created_at": datetime.now(timezone.utc).isoformat(),
        "kdf": {"name": "scrypt", "n": N, "r": R, "p": P, "salt": base64.b64encode(salt).decode()},
        "cipher": {"name": "AES-256-GCM", "nonce": base64.b64encode(nonce).decode(),
                   "ciphertext": base64.b64encode(ciphertext).decode()},
    }


def recover_bundle(bundle, passphrase):
    if not isinstance(bundle, dict) or bundle.get("format") != "TRACE-DF-KEY-ESCROW" or bundle.get("version") != VERSION:
        raise ValueError("Unsupported TRACE-DF escrow bundle.")
    if bundle.get("kdf", {}).get("name") != "scrypt" or bundle.get("cipher", {}).get("name") != "AES-256-GCM":
        raise ValueError("Unsupported escrow cryptographic parameters.")
    kdf, cipher = bundle["kdf"], bundle["cipher"]
    if (kdf.get("n"), kdf.get("r"), kdf.get("p")) != (N, R, P):
        raise ValueError("Escrow KDF parameters do not match the supported policy.")
    salt, nonce = base64.b64decode(kdf["salt"], validate=True), base64.b64decode(cipher["nonce"], validate=True)
    ciphertext = base64.b64decode(cipher["ciphertext"], validate=True)
    if len(salt) != 16 or len(nonce) != 12 or len(ciphertext) != 48:
        raise ValueError("Escrow bundle has invalid cryptographic field lengths.")
    key_id = bundle.get("key_id")
    aad = ("TRACE-DF-KEY-ESCROW:" + str(VERSION) + ":" + key_id).encode("utf-8")
    key = AESGCM(_derive(passphrase, salt)).decrypt(nonce, ciphertext, aad)
    if len(key) != 32:
        raise ValueError("Recovered evidence key has an invalid length.")
    return key, key_id


def write_bundle(path, bundle):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    temporary = path + ".tmp-" + secrets.token_hex(8)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(bundle, stream, indent=2, sort_keys=True)
            stream.write("\\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    finally:
        try:
            os.remove(temporary)
        except FileNotFoundError:
            pass


def read_bundle(path):
    with open(path, "r", encoding="utf-8") as stream:
        bundle = json.load(stream)
    if not isinstance(bundle, dict):
        raise ValueError("Escrow file must contain a JSON object.")
    return bundle
