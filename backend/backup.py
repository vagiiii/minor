"""CLI utility for encrypted daily backups, verification, and recovery."""
import io
import json
import sys
import zipfile
from pathlib import Path
from app import create_app
from app.services.backup_service import (
    _get_backup_fernet,
    create_encrypted_backup,
    list_backups,
    verify_backup_archive,
)


def restore_backup(archive_name: str, target_dir: str = "restored") -> dict:
    app = create_app()
    with app.app_context():
        check = verify_backup_archive(archive_name)
        if not check.get("valid"):
            raise RuntimeError(f"Backup verification failed: {check.get('error')}")
        backup_root: Path = app.config["BACKUP_ROOT"]
        archive_path = (backup_root / Path(archive_name).name).resolve()
        fernet = _get_backup_fernet()
        plain = fernet.decrypt(archive_path.read_bytes())
        out_dir = Path(target_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(plain), "r") as zf:
            zf.extractall(out_dir)
        return {"restored_to": str(out_dir), "files": check.get("file_count")}


def main():
    if len(sys.argv) < 2:
        print("Usage: python backup.py [create | list | verify <name> | restore <name> [target_dir]]")
        sys.exit(1)

    cmd = sys.argv[1].lower()
    app = create_app()
    with app.app_context():
        if cmd == "create":
            print(json.dumps(create_encrypted_backup(), indent=2))
        elif cmd == "list":
            print(json.dumps(list_backups(), indent=2))
        elif cmd == "verify" and len(sys.argv) >= 3:
            print(json.dumps(verify_backup_archive(sys.argv[2]), indent=2))
        elif cmd == "restore" and len(sys.argv) >= 3:
            target = sys.argv[3] if len(sys.argv) >= 4 else "restored"
            print(json.dumps(restore_backup(sys.argv[2], target), indent=2))
        else:
            print("Invalid arguments.")
            sys.exit(1)


if __name__ == "__main__":
    main()
