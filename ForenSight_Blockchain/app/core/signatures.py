
import base64
import binascii

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def sign_message(
    private_key: Ed25519PrivateKey,
    message_hex_or_str: str,
) -> str:

    if not isinstance(private_key, Ed25519PrivateKey):
        raise TypeError("private_key must be an Ed25519PrivateKey.")

    if not isinstance(message_hex_or_str, str):
        raise TypeError("Message must be a string.")

    signature_bytes = private_key.sign(
        message_hex_or_str.encode("utf-8")
    )

    return base64.b64encode(signature_bytes).decode("ascii")


def verify_signature(
    public_key: Ed25519PublicKey,
    message_hex_or_str: str,
    signature_b64: str,
) -> bool:

    if not isinstance(public_key, Ed25519PublicKey):
        return False

    if not isinstance(message_hex_or_str, str):
        return False

    if not isinstance(signature_b64, str):
        return False

    try:
        signature_bytes = base64.b64decode(
            signature_b64.encode("ascii"),
            validate=True,
        )

        # Ed25519 signatures must contain exactly 64 bytes.
        if len(signature_bytes) != 64:
            return False

        public_key.verify(
            signature_bytes,
            message_hex_or_str.encode("utf-8"),
        )

        return True

    except (
        InvalidSignature,
        ValueError,
        TypeError,
        UnicodeEncodeError,
        binascii.Error,
    ):
        return False
