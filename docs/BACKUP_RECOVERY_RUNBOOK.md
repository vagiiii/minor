# TRACE-DF backup and recovery runbook

**Profile:** no-cost, local academic demonstration. **Do not restore over a live data directory.**

## Prerequisites

- Stop investigator uploads and processing before taking an operational backup if the worker may be changing evidence/case state. The CLI uses SQLite's online backup API for a consistent database snapshot, but evidence files can still change if an operator modifies the host directory concurrently.
- Set `TRACEDF_EVIDENCE_ENCRYPTION_KEY` to the active 32-byte key in the application's supported encoding. Keep it out of source control and logs.
- Ensure the destination has enough free disk space and is outside the live database/evidence directories.

## Create and verify

From the repository root, using the configured Flask app:

```sh
flask --app minor:create_app backup --output /secure-backup/trace-df-YYYYMMDD.tracedf
flask --app minor:create_app verify-backup /secure-backup/trace-df-YYYYMMDD.tracedf
```

The backup includes a SQLite online snapshot, an integrity manifest and evidence files, encrypted using the configured AES-GCM key. Verification authenticates the encrypted container and recomputes the database/evidence SHA-256 checksums.

Keep a second copy on a separately controlled removable drive. Record the backup filename, SHA-256 of the encrypted bundle, operator, date/time and physical media custody. A second copy on the same physical disk is not a disaster-recovery copy.

## Staged restore drill

Restore only to a new, empty staging directory:

```sh
flask --app minor:create_app restore-backup /secure-backup/trace-df-YYYYMMDD.tracedf --staging-dir /secure-restore/trace-df-staging
```

The command refuses a non-empty destination and verifies the manifest and evidence files before copying. The staged directory contains `database.sqlite3` and, when included, `evidence/`.

After restore:

1. Open the staged SQLite database read-only and check schema integrity with `PRAGMA integrity_check`.
2. Compare case/evidence counts with the backup manifest and pre-backup record.
3. Recompute each evidence acquisition fingerprint and compare with the stored record.
4. Confirm encrypted evidence can be decrypted with the recovery key.
5. Record the drill date, commit SHA, backup digest, operator, checks performed and result.
6. Keep the live deployment untouched until a separate, approved maintenance cutover plan exists.

## Failure handling

- Wrong key or authentication failure: stop; do not overwrite or delete the source backup.
- Manifest/hash mismatch: quarantine the backup and investigate; never silently accept it.
- Restore path is not empty: choose a new staging path; never clear a live directory to make the command pass.
- Missing recovery key: encrypted material is unrecoverable; do not attempt key guessing.
- After a failed drill, retain the original backup and record the failure.

## Scope and limitations

The CLI creates encrypted, checksum-verified backup bundles and restores to staging. It does not schedule backups, stop services, transfer data to off-site storage, manage keys, or perform an automatic production cutover. For this no-cost academic setup, schedule backups using the host operating system's Task Scheduler/cron only after testing the commands manually. Protect the key and removable media separately. A backup is not immutable storage; an administrator controlling the host or media can replace it.
