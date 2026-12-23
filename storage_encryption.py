"""Streaming AES-256-GCM encryption for evidence files at rest.

File format: magic (5 bytes), nonce (12 bytes), ciphertext, authentication tag (16 bytes).
The key is supplied out of band as URL-safe base64 of exactly 32 random bytes.
"""
import base64
import os
import tempfile
from contextlib import contextmanager

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC = b"TDFE1"
NONCE_BYTES = 12
TAG_BYTES = 16
CHUNK = 1024 * 1024


def load_key(value=None):
    raw = value if value is not None else os.environ.get("TRACEDF_EVIDENCE_ENCRYPTION_KEY", "")
    if not raw:
        return None
    try:
        key = base64.urlsafe_b64decode(raw.encode("ascii"))
    except Exception as exc:
        raise RuntimeError("TRACEDF_EVIDENCE_ENCRYPTION_KEY must be URL-safe base64") from exc
    if len(key) != 32:
        raise RuntimeError("TRACEDF_EVIDENCE_ENCRYPTION_KEY must decode to exactly 32 bytes")
    return key


def encrypted_writer(path, key):
    """Return a context manager that streams plaintext writes into an authenticated file."""
    return _EncryptedWriter(path, key)


class _EncryptedWriter:
    def __init__(self, path, key):
        self.path, self.key = path, key
        self.file = None
        self.encryptor = None

    def __enter__(self):
        nonce = os.urandom(NONCE_BYTES)
        self.file = open(self.path, "xb")
        self.file.write(MAGIC + nonce)
        self.encryptor = Cipher(algorithms.AES(self.key), modes.GCM(nonce)).encryptor()
        return self

    def write(self, data):
        encrypted = self.encryptor.update(data)
        self.file.write(encrypted)

    def flush(self):
        self.file.flush()

    def fileno(self):
        return self.file.fileno()

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                tail = self.encryptor.finalize()
                if tail:
                    self.file.write(tail)
                self.file.write(self.encryptor.tag)
                self.file.flush()
                os.fsync(self.file.fileno())
        finally:
            self.file.close()


def is_encrypted(path):
    with open(path, "rb") as fh:
        return fh.read(len(MAGIC)) == MAGIC


def decrypt_to_path(source, destination, key):
    """Authenticate and decrypt to a new path or a caller-owned secure stream."""
    with open(source, "rb") as src:
        header = src.read(len(MAGIC) + NONCE_BYTES)
        if len(header) != len(MAGIC) + NONCE_BYTES or header[:len(MAGIC)] != MAGIC:
            raise ValueError("unsupported encrypted evidence format")
        nonce = header[len(MAGIC):]
        src.seek(0, os.SEEK_END)
        end = src.tell()
        ciphertext_length = end - len(header) - TAG_BYTES
        if ciphertext_length < 0:
            raise ValueError("encrypted evidence is truncated")
        src.seek(end - TAG_BYTES)
        tag = src.read(TAG_BYTES)
        src.seek(len(header))
        decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
        remaining = ciphertext_length
        owns_output = not hasattr(destination, "write")
        output_context = open(destination, "xb") if owns_output else _BorrowedOutput(destination)
        with output_context as out:
            while remaining:
                chunk = src.read(min(CHUNK, remaining))
                if not chunk:
                    raise ValueError("encrypted evidence is truncated")
                remaining -= len(chunk)
                plain = decryptor.update(chunk)
                if plain:
                    out.write(plain)
            tail = decryptor.finalize()
            if tail:
                out.write(tail)
            out.flush()
            os.fsync(out.fileno())
    if isinstance(destination, (str, bytes, os.PathLike)):
        os.chmod(destination, 0o600)


class _BorrowedOutput:
    """Flush and sync a caller-owned descriptor without closing it."""
    def __init__(self, stream):
        self.stream = stream

    def __enter__(self):
        return self.stream

    def __exit__(self, exc_type, exc, tb):
        self.stream.flush()
        os.fsync(self.stream.fileno())
        return False


@contextmanager
def plaintext_path(path, key=None):
    """Yield a temporary plaintext path for legacy or encrypted evidence; always clean up."""
    if not is_encrypted(path):
        yield path
        return
    if key is None:
        key = load_key()
    if key is None:
        raise RuntimeError("encrypted evidence cannot be opened: encryption key is not configured")
    fd, temporary = tempfile.mkstemp(prefix="tracedf-decrypted-", suffix=".bin")
    try:
        with os.fdopen(fd, "wb") as output:
            decrypt_to_path(path, output, key)
        os.chmod(temporary, 0o600)
        yield temporary
    finally:
        try:
            os.remove(temporary)
        except FileNotFoundError:
            pass


def encrypt_file_in_place(path, key):
    """Atomically encrypt one legacy plaintext file; preserve its original bytes."""
    if is_encrypted(path):
        return False
    directory = os.path.dirname(os.path.abspath(path))
    fd, temporary = tempfile.mkstemp(prefix=".tracedf-encrypt-", dir=directory)
    os.close(fd)
    os.remove(temporary)  # encrypted_writer creates the file with O_EXCL
    try:
        with open(path, "rb") as source, encrypted_writer(temporary, key) as target:
            for chunk in iter(lambda: source.read(CHUNK), b""):
                target.write(chunk)
        os.chmod(temporary, 0o444)
        os.replace(temporary, path)
        return True
    finally:
        try:
            os.remove(temporary)
        except FileNotFoundError:
            pass


def rotate_encrypted_file(path, old_key, new_key):
    """Re-encrypt one evidence file with a new key, atomically preserving plaintext bytes."""
    if not is_encrypted(path):
        raise ValueError("key rotation refuses plaintext evidence; encrypt it first")
    directory = os.path.dirname(os.path.abspath(path))
    fd, temporary = tempfile.mkstemp(prefix=".tracedf-rotate-", dir=directory)
    os.close(fd)
    os.remove(temporary)  # encrypted_writer uses exclusive creation
    try:
        with plaintext_path(path, old_key) as plain:
            with open(plain, "rb") as source, encrypted_writer(temporary, new_key) as target:
                for chunk in iter(lambda: source.read(CHUNK), b""):
                    target.write(chunk)
            os.chmod(temporary, 0o444)
            # Authenticate new ciphertext and compare while the source plaintext still exists.
            with plaintext_path(temporary, new_key) as verified:
                with open(plain, "rb") as expected, open(verified, "rb") as actual:
                    while True:
                        left, right = expected.read(CHUNK), actual.read(CHUNK)
                        if left != right:
                            raise RuntimeError("rotated evidence failed plaintext verification")
                        if not left:
                            break
        os.replace(temporary, path)
        return True
    finally:
        try:
            os.remove(temporary)
        except FileNotFoundError:
            pass
