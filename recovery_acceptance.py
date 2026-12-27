"""Operator-driven clean-host recovery acceptance for TRACE-DF.

This verifies a recovered escrow key, authenticates the backup, restores to a
new staging directory, and compares the restored custody tip and evidence
inventory with separately supplied reference paths. It never prints key data.
"""
import argparse
import base64
import hashlib
import os
import sqlite3
import stat
import sys
from pathlib import Path

from .backup_recovery import restore_to_staging, verify_backup
from .storage_encryption import load_key
from .custody import verify_chain


def _key_from_file(path):
    file_path = Path(path)
    info = file_path.lstat()
    if not stat.S_ISREG(info.st_mode) or file_path.is_symlink():
        raise ValueError("Recovered key path must be a regular, non-symlink file.")
    if os.name == "posix" and stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError("Recovered key file permissions must be 0600 or stricter.")
    encoded = file_path.read_text(encoding="ascii").strip()
    key = load_key(encoded)
    if key is None:
        raise ValueError("Recovered evidence key is empty.")
    return key


def _custody(path):
    db = sqlite3.connect("file:" + str(Path(path).resolve()) + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        result = verify_chain(db)
        row = db.execute("SELECT event_hash FROM custody_events ORDER BY id DESC LIMIT 1").fetchone()
        result["chain_tip"] = row["event_hash"] if row else None
        return result
    finally:
        db.close()


def _inventory(root):
    base = Path(root)
    if not base.is_dir() or base.is_symlink():
        raise ValueError("Reference evidence directory must be a real directory.")
    inventory = {}
    for path in base.rglob("*"):
        if path.is_symlink():
            raise ValueError("Reference evidence tree contains a symbolic link.")
        if path.is_file():
            rel = path.relative_to(base).as_posix()
            digest = hashlib.sha256()
            size = 0
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
                    size += len(chunk)
            inventory[rel] = (digest.hexdigest(), size)
    return inventory


def run(args):
    key = _key_from_file(args.key_file)
    manifest = verify_backup(args.backup, key)
    expected_inventory = {
        item["path"]: (item["sha256"], item["size"])
        for item in manifest.get("evidence_files", [])
    }
    if args.expected_evidence:
        actual = _inventory(args.expected_evidence)
        if actual != expected_inventory:
            raise ValueError("Reference evidence inventory differs from the encrypted backup manifest.")
    restored_manifest = restore_to_staging(args.backup, key, args.staging)
    if restored_manifest != manifest:
        raise ValueError("Backup manifest changed between verification and restoration.")

    restored_db = Path(args.staging) / "database.sqlite3"
    restored_chain = _custody(restored_db)
    if not restored_chain.get("valid"):
        raise ValueError("Restored custody chain failed verification.")
    if args.expected_db:
        reference_chain = _custody(args.expected_db)
        if not reference_chain.get("valid"):
            raise ValueError("Reference database custody chain is invalid.")
        if (restored_chain.get("chain_tip") != reference_chain.get("chain_tip")
                or restored_chain.get("events_checked") != reference_chain.get("events_checked")):
            raise ValueError("Restored custody chain does not match the supplied reference database.")

    restored_evidence = Path(args.staging) / "evidence"
    restored_inventory = _inventory(restored_evidence) if restored_evidence.exists() else {}
    if restored_inventory != expected_inventory:
        raise ValueError("Restored evidence inventory differs from the backup manifest.")

    print("PASS: escrow key accepted; backup authenticated; database integrity and custody chain verified.")
    print("PASS: restored evidence inventory matches the backup manifest.")
    print("Evidence files restored:", len(restored_inventory))
    print("Custody events verified:", restored_chain.get("events_checked"))
    print("Custody chain tip:", restored_chain.get("chain_tip"))
    print("Staging directory:", Path(args.staging).resolve())
    print("NOTE: This is a recovery drill, not live cutover. Preserve the original system and review access controls.")


def main():
    parser = argparse.ArgumentParser(description="Verify and restore a TRACE-DF backup into a clean staging directory.")
    sub = parser.add_subparsers(dest="command", required=True)
    drill = sub.add_parser("verify-and-restore")
    drill.add_argument("--backup", required=True)
    drill.add_argument("--key-file", required=True)
    drill.add_argument("--staging", required=True)
    drill.add_argument("--expected-evidence")
    drill.add_argument("--expected-db")
    args = parser.parse_args()
    try:
        run(args)
    except Exception as exc:
        print("Recovery drill FAILED:", str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
