"""Encrypted, integrity-checked TRACE-DF backup bundles.

Restore deliberately materializes into a new staging directory. Operators must
stop services and perform the documented cutover after verifying the staged copy.
"""
import hashlib
import json
import os
import sqlite3
import tarfile
import tempfile
from datetime import datetime, timezone

from .storage_encryption import encrypted_writer, plaintext_path


def create_backup(db_path, evidence_dir, destination, key, include_evidence=True):
    db_path = os.path.abspath(db_path)
    evidence_dir = os.path.abspath(evidence_dir)
    destination = os.path.abspath(destination)
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tracedf-backup-") as work:
        snapshot = os.path.join(work, "database.sqlite3")
        source = sqlite3.connect(db_path)
        target = sqlite3.connect(snapshot)
        try:
            source.backup(target)
            target.commit()
        finally:
            target.close()
            source.close()
        manifest = {
            "format": "TRACE-DF encrypted backup v1",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "database_sha256": _sha256(snapshot),
            "includes_evidence": bool(include_evidence),
            "evidence_files": [],
        }
        if include_evidence and os.path.isdir(evidence_dir):
            for root, _dirs, files in os.walk(evidence_dir):
                for name in sorted(files):
                    full = os.path.join(root, name)
                    rel = os.path.relpath(full, evidence_dir).replace(os.sep, "/")
                    manifest["evidence_files"].append({"path": rel, "sha256": _sha256(full), "size": os.path.getsize(full)})
        manifest_path = os.path.join(work, "manifest.json")
        with open(manifest_path, "w", encoding="utf-8") as stream:
            json.dump(manifest, stream, sort_keys=True, separators=(",", ":"))
        archive = os.path.join(work, "bundle.tar")
        with tarfile.open(archive, "w") as tar:
            tar.add(snapshot, arcname="database.sqlite3")
            tar.add(manifest_path, arcname="manifest.json")
            if include_evidence and os.path.isdir(evidence_dir):
                tar.add(evidence_dir, arcname="evidence")
        with open(archive, "rb") as source, encrypted_writer(destination, key) as encrypted:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                encrypted.write(chunk)
    return manifest


def verify_backup(backup_path, key):
    with tempfile.TemporaryDirectory(prefix="tracedf-verify-") as work:
        with plaintext_path(backup_path, key) as plain:
            with tarfile.open(plain, "r:") as tar:
                _validate_members(tar)
                manifest = json.load(tar.extractfile("manifest.json"))
                db_member = tar.extractfile("database.sqlite3")
                db_path = os.path.join(work, "database.sqlite3")
                with open(db_path, "wb") as target:
                    while True:
                        chunk = db_member.read(1024 * 1024)
                        if not chunk:
                            break
                        target.write(chunk)
                if _sha256(db_path) != manifest["database_sha256"]:
                    raise ValueError("database snapshot checksum mismatch")
                for item in manifest.get("evidence_files", []):
                    member = tar.extractfile("evidence/" + item["path"])
                    if member is None:
                        raise ValueError("evidence file missing from backup: " + item["path"])
                    digest = hashlib.sha256()
                    size = 0
                    for chunk in iter(lambda: member.read(1024 * 1024), b""):
                        digest.update(chunk)
                        size += len(chunk)
                    if digest.hexdigest() != item["sha256"] or size != item["size"]:
                        raise ValueError("evidence checksum mismatch: " + item["path"])
                return manifest


def restore_to_staging(backup_path, key, staging_dir):
    """Restore into an empty directory; never overwrite live DB/evidence paths."""
    staging_dir = os.path.abspath(staging_dir)
    if os.path.exists(staging_dir) and os.listdir(staging_dir):
        raise ValueError("restore staging directory must be empty")
    os.makedirs(staging_dir, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tracedf-restore-") as work:
        with plaintext_path(backup_path, key) as plain:
            with tarfile.open(plain, "r:") as tar:
                _validate_members(tar)
                tar.extractall(work)
        manifest_path = os.path.join(work, "manifest.json")
        with open(manifest_path, encoding="utf-8") as stream:
            manifest = json.load(stream)
        db_path = os.path.join(work, "database.sqlite3")
        if _sha256(db_path) != manifest["database_sha256"]:
            raise ValueError("database snapshot checksum mismatch")
        for item in manifest.get("evidence_files", []):
            candidate = os.path.join(work, "evidence", item["path"])
            if not os.path.isfile(candidate) or _sha256(candidate) != item["sha256"]:
                raise ValueError("evidence checksum mismatch: " + item["path"])
        import shutil
        shutil.copy2(db_path, os.path.join(staging_dir, "database.sqlite3"))
        if os.path.isdir(os.path.join(work, "evidence")):
            shutil.copytree(os.path.join(work, "evidence"), os.path.join(staging_dir, "evidence"), dirs_exist_ok=True)
        return manifest


def _validate_members(tar):
    seen = set()
    required = {"database.sqlite3", "manifest.json"}
    found = set()
    for member in tar.getmembers():
        # Treat both POSIX and Windows separators as path separators before
        # validation, regardless of the host running the restore.
        name = member.name.replace("\\\\", "/").replace("\\", "/")
        parts = name.split("/")
        if (not name or name.startswith("/") or
                (len(name) >= 2 and name[1] == ":") or
                any(part in ("", ".", "..") for part in parts)):
            raise ValueError("unsafe path in backup archive")
        if name in seen:
            raise ValueError("duplicate path in backup archive")
        seen.add(name)
        if not (name in required or name == "evidence" or name.startswith("evidence/")):
            raise ValueError("unexpected backup archive member")
        if member.issym() or member.islnk() or member.isdev() or member.isfifo():
            raise ValueError("links and special files are not allowed in backup archives")
        if name in required:
            if not member.isfile():
                raise ValueError("required backup member must be a regular file")
            found.add(name)
        elif name == "evidence":
            if not member.isdir():
                raise ValueError("evidence root must be a directory")
        elif not (member.isfile() or member.isdir()):
            raise ValueError("unsupported evidence backup member type")
    if found != required:
        raise ValueError("backup archive is missing required database or manifest")


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
