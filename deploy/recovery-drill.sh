#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
: "${TRACEDF_RECOVERY_KEY_FILE:?Set path to a protected key file from the approved escrow recovery process}"
: "${TRACEDF_RECOVERY_BACKUP:?Set path to the encrypted TRACE-DF backup}"
: "${TRACEDF_RECOVERY_STAGE:?Set a new, empty staging destination}"
: "${TRACEDF_RECOVERY_EVIDENCE_DIR:?Set the evidence destination to compare with the restored evidence tree}"
: "${TRACEDF_RECOVERY_DB_PATH:?Set the expected live or reference database path for custody comparison}"
PYTHON="${TRACEDF_PYTHON:-/opt/trace-df/.venv/bin/python}"
KEY_FILE="$TRACEDF_RECOVERY_KEY_FILE"
test -f "$KEY_FILE"
test ! -L "$KEY_FILE"
test -s "$KEY_FILE"
chmod 600 "$KEY_FILE"
"$PYTHON" -m minor.recovery_acceptance verify-and-restore \
  --backup "$TRACEDF_RECOVERY_BACKUP" \
  --key-file "$KEY_FILE" \
  --staging "$TRACEDF_RECOVERY_STAGE" \
  --expected-evidence "$TRACEDF_RECOVERY_EVIDENCE_DIR" \
  --expected-db "$TRACEDF_RECOVERY_DB_PATH"
