import hashlib
import io
import json
import os
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cryptography.fernet import Fernet
from flask import current_app


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _get_backup_fernet() -> Fernet:
    key = current_app.config.get("DATA_ENCRYPTION_KEY", "")
    if not key or key == "replace-with-fernet-base64-key":
        raise RuntimeError(
            "DATA_ENCRYPTION_KEY must be set to a valid Fernet key before creating encrypted backups."
        )
    return Fernet(key.encode("utf-8"))


def create_encrypted_backup() -> dict:
    """
    Bundles the database (SQLite file or pg_dump note/URL export),
    stored evidence vault files, and a SHA-256 manifest into an encrypted archive.
    Applies retention policy automatically.
    """
    fernet = _get_backup_fernet()
    backup_root: Path = current_app.config["BACKUP_ROOT"]
    storage_root: Path = current_app.config["STORAGE_ROOT"]
    db_uri: str = current_app.config["SQLALCHEMY_DATABASE_URI"]

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    manifest: dict = {
        "created_at": stamp,
        "files": {},
        "database_uri_scheme": db_uri.split(":", 1)[0],
    }

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # 1. Database snapshot (SQLite direct copy; for PostgreSQL invoke pg_dump via CLI)
        if db_uri.startswith("sqlite:///"):
            db_file = Path(db_uri[len("sqlite:///"):])
            if db_file.exists():
                raw = db_file.read_bytes()
                zf.writestr("database/tracedf.db", raw)
                manifest["files"]["database/tracedf.db"] = _sha256_bytes(raw)
        else:
            manifest["note"] = (
                "PostgreSQL configured. Run pg_dump in your scheduled host job alongside "
                "this encrypted evidence archive and store the key separately."
            )

        # 2. Evidence vault files
        if storage_root.exists():
            for file_path in storage_root.rglob("*"):
                if file_path.is_file():
                    rel = file_path.relative_to(storage_root).as_posix()
                    arc_name = f"evidence/{rel}"
                    raw = file_path.read_bytes()
                    zf.writestr(arc_name, raw)
                    manifest["files"][arc_name] = _sha256_bytes(raw)

        zf.writestr("manifest.json", json.dumps(manifest, indent=2))

    encrypted_blob = fernet.encrypt(buf.getvalue())
    archive_name = f"tracedf_backup_{stamp}.enc"
    archive_path = backup_root / archive_name
    archive_path.write_bytes(encrypted_blob)
    try:
        os.chmod(archive_path, 0o600)
    except OSError:
        pass

    archive_sha256 = _sha256_bytes(encrypted_blob)
    (backup_root / f"{archive_name}.sha256").write_text(archive_sha256, encoding="utf-8")

    pruned = _apply_retention_policy(backup_root, current_app.config.get("BACKUP_RETENTION_DAYS", 30))

    return {
        "archive_name": archive_name,
        "size_bytes": len(encrypted_blob),
        "sha256": archive_sha256,
        "file_count": len(manifest["files"]),
        "created_at": stamp,
        "pruned_old_backups": pruned,
    }


def verify_backup_archive(archive_name: str) -> dict:
    backup_root: Path = current_app.config["BACKUP_ROOT"]
    archive_path = (backup_root / Path(archive_name).name).resolve()
    if backup_root.resolve() not in archive_path.parents or not archive_path.exists():
        return {"valid": False, "error": "Backup archive not found."}

    blob = archive_path.read_bytes()
    actual_sha = _sha256_bytes(blob)
    sha_file = backup_root / f"{archive_path.name}.sha256"
    if sha_file.exists():
        expected_sha = sha_file.read_text(encoding="utf-8").strip()
        if actual_sha != expected_sha:
            return {"valid": False, "error": "Archive SHA-256 mismatch."}

    fernet = _get_backup_fernet()
    plain = fernet.decrypt(blob)
    with zipfile.ZipFile(io.BytesIO(plain), "r") as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        for arc_name, expected in manifest.get("files", {}).items():
            if _sha256_bytes(zf.read(arc_name)) != expected:
                return {"valid": False, "error": f"Inner file integrity mismatch: {arc_name}"}

    return {
        "valid": True,
        "archive_name": archive_path.name,
        "file_count": len(manifest.get("files", {})),
        "created_at": manifest.get("created_at"),
        "sha256": actual_sha,
    }


def list_backups() -> list[dict]:
    backup_root: Path = current_app.config["BACKUP_ROOT"]
    items = []
    for p in sorted(backup_root.glob("tracedf_backup_*.enc"), reverse=True):
        sha_file = backup_root / f"{p.name}.sha256"
        items.append({
            "archive_name": p.name,
            "size_bytes": p.stat().st_size,
            "modified_at": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat(),
            "sha256": sha_file.read_text(encoding="utf-8").strip() if sha_file.exists() else None,
        })
    return items


def _apply_retention_policy(backup_root: Path, retention_days: int) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    removed = 0
    for p in backup_root.glob("tracedf_backup_*.enc"):
        mtime = datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc)
        if mtime < cutoff:
            p.unlink(missing_ok=True)
            (backup_root / f"{p.name}.sha256").unlink(missing_ok=True)
            removed += 1
    return removed
