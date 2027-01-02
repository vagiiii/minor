import hashlib
import mimetypes
import os
import re
import shutil
import uuid
from pathlib import Path
from werkzeug.utils import secure_filename
from flask import current_app

IMAGE_EXTS = {"jpg", "jpeg", "png", "gif", "webp", "tif", "tiff", "bmp", "heic"}
VIDEO_EXTS = {"mp4", "mov", "avi", "mkv", "webm", "wmv", "m4v"}
AUDIO_EXTS = {"mp3", "wav", "flac", "ogg", "m4a", "aac", "wma"}
DOC_EXTS = {"pdf", "txt", "csv", "json", "xml", "log", "md", "rtf", "html", "htm", "eml", "doc", "docx", "xls", "xlsx", "ppt", "pptx"}

# Basic magic-byte sanity checks for dangerous disguised executables
DISALLOWED_MAGIC_PREFIXES = (
    b"MZ",        # Windows PE executable
    b"\x7fELF",   # Linux ELF executable
    b"\xfe\xed\xfa", # Mach-O
    b"\xca\xfe\xba\xbe", # Mach-O fat / Java class
)


def get_extension(filename: str) -> str:
    if "." not in filename:
        return ""
    return filename.rsplit(".", 1)[1].lower().strip()


def classify_category(ext: str) -> str:
    if ext in IMAGE_EXTS:
        return "image"
    if ext in VIDEO_EXTS:
        return "video"
    if ext in AUDIO_EXTS:
        return "audio"
    if ext in DOC_EXTS:
        return "document"
    return "other"


def safe_original_name(filename: str) -> str:
    base = os.path.basename(filename or "evidence_file")
    base = re.sub(r"[\x00-\x1f\x7f<>:\"/\\|?*]", "_", base).strip()
    return base[:240] or "evidence_file"


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_stream_sha256(file_storage) -> tuple[str, int]:
    h = hashlib.sha256()
    size = 0
    file_storage.stream.seek(0)
    for chunk in iter(lambda: file_storage.stream.read(1024 * 1024), b""):
        h.update(chunk)
        size += len(chunk)
    file_storage.stream.seek(0)
    return h.hexdigest(), size


def quarantine_and_store(file_storage, case_code: str) -> dict:
    """
    1. Validate extension and non-empty filename
    2. Save to quarantine first
    3. Inspect magic bytes and calculate SHA-256
    4. Move to immutable case evidence vault with UUID filename
    """
    raw_name = file_storage.filename or ""
    original_name = safe_original_name(raw_name)
    ext = get_extension(original_name)
    allowed = current_app.config["ALLOWED_EXTENSIONS"]

    if not ext or ext not in allowed:
        raise ValueError(f"Unsupported or disallowed file extension: '.{ext or 'none'}'.")

    quarantine_root: Path = current_app.config["QUARANTINE_ROOT"]
    storage_root: Path = current_app.config["STORAGE_ROOT"]

    token = uuid.uuid4().hex
    q_path = quarantine_root / f"{token}.{ext}"

    try:
        file_storage.save(str(q_path))
        size_bytes = q_path.stat().st_size
        if size_bytes == 0:
            raise ValueError("Uploaded file is empty.")

        with open(q_path, "rb") as f:
            head = f.read(16)
        for prefix in DISALLOWED_MAGIC_PREFIXES:
            if head.startswith(prefix):
                raise ValueError("Executable binary content detected and rejected for security.")

        sha256_hex = compute_file_sha256(q_path)

        safe_case_dir = re.sub(r"[^A-Za-z0-9_-]", "", case_code) or "unknown"
        case_vault_dir = storage_root / safe_case_dir
        case_vault_dir.mkdir(parents=True, exist_ok=True)

        safe_name = f"{uuid.uuid4().hex}_{secure_filename(original_name)[:64]}"
        if not safe_name.lower().endswith(f".{ext}"):
            safe_name = f"{safe_name}.{ext}"

        dest_path = case_vault_dir / safe_name
        shutil.move(str(q_path), str(dest_path))

        # Restrict write permissions on stored original evidence (best effort on Windows/POSIX)
        try:
            os.chmod(dest_path, 0o444)
        except OSError:
            pass

        mime = file_storage.mimetype or mimetypes.guess_type(original_name)[0] or "application/octet-stream"
        rel_path = f"{safe_case_dir}/{safe_name}"

        return {
            "original_filename": original_name,
            "safe_storage_name": safe_name,
            "storage_rel_path": rel_path,
            "full_path": dest_path,
            "file_category": classify_category(ext),
            "mime_type": mime[:128],
            "file_size_bytes": size_bytes,
            "sha256_hash": sha256_hex,
        }
    finally:
        if q_path.exists():
            try:
                q_path.unlink()
            except OSError:
                pass


def resolve_evidence_path(storage_rel_path: str) -> Path:
    """Prevent path traversal when resolving stored evidence files."""
    storage_root: Path = current_app.config["STORAGE_ROOT"].resolve()
    candidate = (storage_root / storage_rel_path).resolve()
    if storage_root not in candidate.parents and candidate != storage_root:
        raise ValueError("Invalid evidence storage path.")
    return candidate
