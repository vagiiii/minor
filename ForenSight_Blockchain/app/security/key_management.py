
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from app.config.settings import settings


def _public_key_pem(private_key: Ed25519PrivateKey) -> bytes:
    return private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def _write_public_key(
    public_path: Path,
    private_key: Ed25519PrivateKey,
) -> None:
    public_path.parent.mkdir(parents=True, exist_ok=True)

    expected_pem = _public_key_pem(private_key)

    if public_path.exists():
        existing_key = load_public_key_from_pem(
            public_path.read_bytes()
        )

        existing_bytes = existing_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )

        expected_bytes = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )

        if existing_bytes != expected_bytes:
            raise ValueError(
                "Configured public key does not match the private key."
            )

        return

    public_path.write_bytes(expected_pem)


def generate_ed25519_keypair(
    private_path: Path,
    public_path: Path,
) -> None:

    private_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.parent.mkdir(parents=True, exist_ok=True)

    # Never silently replace an existing key.
    if private_path.exists() or public_path.exists():
        raise FileExistsError(
            "A signing key file already exists. "
            "Refusing to overwrite existing keys."
        )

    private_key = Ed25519PrivateKey.generate()

    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    public_pem = _public_key_pem(private_key)

    try:
        private_path.write_bytes(private_pem)

        try:
            private_path.chmod(0o600)
        except OSError:
            pass

        public_path.write_bytes(public_pem)

    except Exception:
        # Remove partially generated files.
        for path in (private_path, public_path):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

        raise


def load_private_key(
    path: Path | None = None,
) -> Ed25519PrivateKey:

    target = path or settings.SIGNING_PRIVATE_KEY_PATH
    public_path = settings.SIGNING_PUBLIC_KEY_PATH

    if not target.exists():

        if public_path.exists():
            raise FileNotFoundError(
                "Public key exists but private key is missing. "
                "Refusing to generate a replacement key."
            )

        generate_ed25519_keypair(
            target,
            public_path,
        )

    pem_data = target.read_bytes()

    try:
        key = serialization.load_pem_private_key(
            pem_data,
            password=None,
        )
    except (ValueError, TypeError) as exc:
        raise ValueError(
            "Unable to load the configured private key."
        ) from exc

    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError(
            "Expected an Ed25519 private key."
        )

    # Ensure the public key matches the loaded private key.
    _write_public_key(
        public_path,
        key,
    )

    return key


def load_public_key_from_pem(
    pem_bytes: bytes,
) -> Ed25519PublicKey:

    try:
        key = serialization.load_pem_public_key(pem_bytes)
    except (ValueError, TypeError) as exc:
        raise ValueError(
            "Unable to load the configured public key."
        ) from exc

    if not isinstance(key, Ed25519PublicKey):
        raise ValueError(
            "Expected an Ed25519 public key."
        )

    return key


def get_active_public_key_pem() -> str:

    private_key = load_private_key()

    public_pem = _public_key_pem(private_key)

    return public_pem.decode("utf-8")
