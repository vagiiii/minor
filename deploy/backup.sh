#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
: "${TRACEDF_BACKUP_DIR:?Set TRACEDF_BACKUP_DIR in /etc/trace-df/backup.env}"
: "${TRACEDF_EVIDENCE_ENCRYPTION_KEY:?Set evidence encryption key through secret manager}"
: "${TRACEDF_RETENTION_DAYS:=30}"
mkdir -p "$TRACEDF_BACKUP_DIR"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
target="$TRACEDF_BACKUP_DIR/tracedf-$stamp.tdf"
flask --app minor:create_app backup --output "$target"
flask --app minor:create_app verify-backup "$target"
find "$TRACEDF_BACKUP_DIR" -maxdepth 1 -type f -name 'tracedf-*.tdf' -mtime +"$TRACEDF_RETENTION_DAYS" -delete
