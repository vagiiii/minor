"""Encrypted, integrity-checked TRACE-DF backup bundles.

Restore deliberately materializes into a new staging directory. Operators must
stop services and perform the documented cutover after verifying the staged copy.
"""
import hashlib
import json
import os
import sqlite3
import stat
import shutil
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
            for root, dirs, files in os.walk(evidence_dir, followlinks=False):
                for name in list(dirs):
                    if os.path.islink(os.path.join(root, name)):
                        raise ValueError("evidence backup refuses symbolic-link directories")
                for name in sorted(files):
                    full = os.path.join(root, name)
                    info = os.lstat(full)
                    if not stat.S_ISREG(info.st_mode):
                        raise ValueError("evidence backup accepts regular files only")
                    if info.st_size > 5 * 1024 * 1024 * 1024:
                        raise ValueError("evidence file exceeds the 5 GiB backup limit")
                    rel = os.path.relpath(full, evidence_dir).replace(os.sep, "/")
                    manifest["evidence_files"].append({"path": rel, "sha256": _sha256(full), "size": info.st_size})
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
                _validate_manifest(manifest)
                _validate_evidence_members(tar, manifest)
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
                _validate_sqlite_database(db_path)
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
    """Restore and verify into a prepared directory, then atomically publish it.

    The target must be absent or an empty directory. A failed restore never leaves
    a partially populated target directory.
    """
    staging_dir = os.path.abspath(staging_dir)
    if os.path.lexists(staging_dir):
        if os.path.islink(staging_dir) or not os.path.isdir(staging_dir):
            raise ValueError("restore staging path must be a real directory")
        if os.listdir(staging_dir):
            raise ValueError("restore staging directory must be empty")

    parent = os.path.dirname(staging_dir)
    os.makedirs(parent, exist_ok=True)
    prepared_dir = tempfile.mkdtemp(prefix=".tracedf-restore-stage-", dir=parent)
    try:
        with tempfile.TemporaryDirectory(prefix="tracedf-restore-") as work:
            with plaintext_path(backup_path, key) as plain:
                with tarfile.open(plain, "r:") as tar:
                    _validate_members(tar)
                    manifest = json.load(tar.extractfile("manifest.json"))
                    _validate_manifest(manifest)
                    _validate_evidence_members(tar, manifest)
                    _extract_validated_archive(tar, work)

            manifest_path = os.path.join(work, "manifest.json")
            with open(manifest_path, encoding="utf-8") as stream:
                manifest = json.load(stream)
            _validate_manifest(manifest)
            db_path = os.path.join(work, "database.sqlite3")
            if _sha256(db_path) != manifest["database_sha256"]:
                raise ValueError("database snapshot checksum mismatch")
            _validate_sqlite_database(db_path)
            for item in manifest.get("evidence_files", []):
                candidate = os.path.join(work, "evidence", item["path"])
                if not os.path.isfile(candidate) or _sha256(candidate) != item["sha256"]:
                    raise ValueError("evidence checksum mismatch: " + item["path"])

            shutil.copy2(db_path, os.path.join(prepared_dir, "database.sqlite3"))
            evidence_source = os.path.join(work, "evidence")
            if os.path.isdir(evidence_source):
                shutil.copytree(evidence_source, os.path.join(prepared_dir, "evidence"))

        # Recheck the target immediately before publication. os.replace is on
        # the same filesystem because the prepared directory is a sibling.
        if os.path.lexists(staging_dir):
            if os.path.islink(staging_dir) or not os.path.isdir(staging_dir) or os.listdir(staging_dir):
                raise ValueError("restore staging directory changed during restore")
            os.rmdir(staging_dir)
        os.replace(prepared_dir, staging_dir)
        prepared_dir = None
        return manifest
    finally:
        if prepared_dir and os.path.isdir(prepared_dir):
            shutil.rmtree(prepared_dir, ignore_errors=True)


def _validate_sqlite_database(path):
    connection = sqlite3.connect("file:" + os.path.abspath(path) + "?mode=ro", uri=True)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise ValueError("SQLite integrity_check failed")
        foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
        if foreign_key_errors:
            raise ValueError("SQLite foreign_key_check failed")
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        if "custody_events" in tables:
            from .custody import verify_chain
            connection.row_factory = sqlite3.Row
            verification = verify_chain(connection)
            if not verification["valid"]:
                raise ValueError(
                    "restored custody chain is invalid at event "
                    + str(verification["first_invalid_event_id"])
                )
    finally:
        connection.close()


def _validate_evidence_members(tar, manifest):
    expected = {"evidence/" + item["path"] for item in manifest["evidence_files"]}
    actual = set()
    for member in tar.getmembers():
        name = member.name.replace("\\\\", "/").replace("\\", "/")
        if name.startswith("evidence/") and member.isfile():
            actual.add(name)
    if actual != expected:
        raise ValueError("evidence archive entries do not exactly match the checksummed manifest")


def _extract_validated_archive(tar, destination):
    root = os.path.abspath(destination)
    for member in tar.getmembers():
        name = member.name.replace("\\\\", "/").replace("\\", "/")
        target = os.path.abspath(os.path.join(root, *name.split("/")))
        if os.path.commonpath((root, target)) != root:
            raise ValueError("archive member escaped the restore staging directory")
        if member.isdir():
            os.makedirs(target, mode=0o700, exist_ok=True)
            continue
        source = tar.extractfile(member)
        if source is None:
            raise ValueError("archive member could not be read")
        os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as output, source:
            shutil.copyfileobj(source, output, length=1024 * 1024)


def _validate_manifest(manifest):
    if (not isinstance(manifest, dict)
            or manifest.get("format") != "TRACE-DF encrypted backup v1"
            or not isinstance(manifest.get("database_sha256"), str)
            or len(manifest["database_sha256"]) != 64
            or any(ch not in "0123456789abcdef" for ch in manifest["database_sha256"])
            or type(manifest.get("includes_evidence")) is not bool
            or not isinstance(manifest.get("evidence_files"), list)
            or len(manifest["evidence_files"]) > 100000
            or (not manifest["includes_evidence"] and manifest["evidence_files"])):
        raise ValueError("backup manifest has an unsupported or invalid structure")
    seen = set()
    for item in manifest["evidence_files"]:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise ValueError("backup manifest contains an invalid evidence entry")
        name = item["path"].replace("\\", "/")
        parts = name.split("/")
        if (not name or name.startswith("/") or (len(name) >= 2 and name[1] == ":")
                or any(part in ("", ".", "..") for part in parts)
                or name in seen or type(item.get("size")) is not int
                or item["size"] < 0 or item["size"] > 5 * 1024 * 1024 * 1024
                or not isinstance(item.get("sha256"), str) or len(item["sha256"]) != 64
                or any(ch not in "0123456789abcdef" for ch in item["sha256"])):
            raise ValueError("backup manifest contains an unsafe or malformed evidence entry")
        seen.add(name)


def _validate_members(tar):
    seen = set()
    required = {"database.sqlite3", "manifest.json"}
    found = set()
    members = tar.getmembers()
    if len(members) > 100000:
        raise ValueError("backup archive contains too many entries")
    total_size = 0
    for member in members:
        if member.size < 0 or member.size > 5 * 1024 * 1024 * 1024:
            raise ValueError("backup member exceeds the 5 GiB per-file limit")
        total_size += member.size
        if total_size > 20 * 1024 * 1024 * 1024:
            raise ValueError("backup archive exceeds the 20 GiB expanded-size limit")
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
        if member.issym() or member.islnk() or member.isdev() or member.isfifo() or getattr(member, "issparse", lambda: False)():
            raise ValueError("links, sparse files and special files are not allowed in backup archives")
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
