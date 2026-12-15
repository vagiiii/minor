from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from app.core.signatures import sign_message, verify_signature


def test_ed25519_sign_verify_and_invalid():
    sk1 = Ed25519PrivateKey.generate()
    sk2 = Ed25519PrivateKey.generate()
    sig = sign_message(sk1, "payload-digest")
    assert verify_signature(sk1.public_key(), "payload-digest", sig) is True
    assert verify_signature(sk1.public_key(), "modified-digest", sig) is False
    assert verify_signature(sk2.public_key(), "payload-digest", sig) is False
