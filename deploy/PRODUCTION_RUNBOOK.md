# TRACE-DF hardened Linux deployment and operational acceptance

This deployment profile is for a dedicated Linux host (Ubuntu 24.04 LTS or a supported equivalent) administered by the institution. It intentionally does not require Docker. Do not expose Gunicorn directly to the internet. Run the API behind Caddy or an equivalent TLS reverse proxy.

## 1. Host layout and service accounts

Create a dedicated unprivileged account and protected data directories:

```sh
sudo useradd --system --home /nonexistent --shell /usr/sbin/nologin tracedf
sudo install -d -o tracedf -g tracedf -m 0700 /var/lib/trace-df/db /var/lib/trace-df/evidence /var/lib/trace-df/tmp
sudo install -d -o root -g tracedf -m 0750 /etc/trace-df
sudo install -d -o tracedf -g tracedf -m 0700 /var/backups/trace-df
```

Install Python 3.12, a C compiler/build dependencies required by pinned Python packages, Caddy, and espeak-ng from the OS package manager. Create `/opt/trace-df` as the deployment parent and check out this repository into `/opt/trace-df/minor` (the Python package directory must therefore be `/opt/trace-df/minor`, matching `minor.wsgi:app` and `PYTHONPATH=/opt/trace-df` in the units). Create the virtual environment at `/opt/trace-df/.venv`, install `/opt/trace-df/minor/requirements.txt`, and build the frontend from `/opt/trace-df/minor/frontend` using its checked-in lockfile. Publish the resulting static assets to `/var/www/trace-df`.

## 2. Configuration and secret handling

Create root-managed configuration files; do not commit them:

- `/etc/trace-df/web.env`
- `/etc/trace-df/worker.env`
- `/etc/trace-df/backup.env`

Set ownership to `root:tracedf`, mode `0640`. Use your institution's approved secret manager to provision values to these files at deployment time. If no managed secret manager is available, use root-owned systemd credentials or a root-only file mounted at service start, with documented rotation and access review; do not store secrets in Git or user-readable environment files. Do not store secrets in Git, shell history, CI logs, backups in plaintext, or developer workstations.

Required application settings:

- `TRACEDF_DATA=/var/lib/trace-df`
- `TRACEDF_DB_PATH=/var/lib/trace-df/db/tracedf.sqlite3`
- `TRACEDF_QUARANTINE_DIR=/var/lib/trace-df/evidence`
- `TRACEDF_REQUIRE_EVIDENCE_ENCRYPTION=true`
- `TRACEDF_EVIDENCE_ENCRYPTION_KEY=<URL-safe-base64 of 32 cryptographically random bytes>`
- `TRACEDF_EMBEDDED_WORKER=false`
- `TRACEDF_CORS_ORIGIN=https://trace-df.example.edu`
- `TRACEDF_MAX_UPLOAD_BYTES=524288000`

Generate the key on a trusted provisioning host using a cryptographic random generator; never use a human password as the evidence encryption key. Escrow the key using the CLI below and store the encrypted bundle and passphrase in separate, access-controlled systems. Key rotation is an operational migration and must be tested against a copy of the evidence store before production.

For semantic historical retrieval, install Ollama and a vetted embedding model on the host or a separate trusted internal inference server. Configure `TRACE_DF_EMBEDDING_URL` and `TRACE_DF_EMBEDDING_MODEL`. For example, a local Ollama endpoint is `http://127.0.0.1:11434`; pull an institution-approved embedding model before enabling the feature. Do not point the setting at an arbitrary internet endpoint. The API deliberately returns unavailable rather than silently substituting lexical search when semantic embedding fails.

## 3. Start the API and isolated parser worker

Review and adapt the supplied systemd unit paths and writable directories for the actual host. The API service listens only on loopback. Enable it:

```sh
sudo cp deploy/tracedf-web.service /etc/systemd/system/
sudo cp deploy/tracedf-worker.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now tracedf-web.service tracedf-worker.service
sudo systemctl status tracedf-web.service tracedf-worker.service
```

The worker unit uses systemd sandbox controls, including no-new-privileges, private temporary storage/devices/network, a read-only application tree, restricted capabilities and resource ceilings. Review every `ReadWritePaths`, `Limit*`, and syscall restriction against the host's actual directories and parser dependencies. The unit's `PrivateNetwork=true` intentionally prevents parser jobs from making network connections. If an approved parser requires network access, do not casually remove this control: isolate that parser separately and document the exception.

Before enabling evidence processing, run the supplied Linux host acceptance script as an administrator after creating the service account, directories and worker environment file:

```sh
sudo bash deploy/verify-linux-host.sh
```

The script validates systemd unit syntax, starts the actual worker service, and checks its live process for non-root execution, seccomp mode, no-new-privileges, a private network namespace and a separate mount namespace. It fails closed if the worker cannot start or the expected kernel-enforced controls are absent. Keep its output with the deployment record. This check does not replace adversarial parser testing or independent security review.

The unit is a deployment baseline, not a substitute for a tested syscall policy. Validate it on the target Linux kernel with representative image, audio, video, PDF, archive and memory samples. Confirm parser child processes inherit the restrictions, resource limits terminate runaway parsers, temporary plaintext is removed after success and failure, and the worker can only write to its assigned evidence/database/temp directories. Windows development is not an equivalent isolation test.

## 4. TLS reverse proxy and static frontend

Publish the built frontend to `/var/www/trace-df`. Adapt `deploy/Caddyfile.example` to the institution-controlled DNS name and configure Caddy to serve the static build and proxy API requests. A suitable site block is:

```caddyfile
trace-df.example.edu {
    encode zstd gzip
    header {
        Strict-Transport-Security "max-age=31536000; includeSubDomains"
        X-Content-Type-Options "nosniff"
        X-Frame-Options "DENY"
        Referrer-Policy "no-referrer"
        Permissions-Policy "camera=(), microphone=(), geolocation=()"
        -Server
    }
    root * /var/www/trace-df
    handle /api/* {
        reverse_proxy 127.0.0.1:8000
    }
    handle {
        try_files {path} /index.html
        file_server
    }
}
```

Only enable HSTS after HTTPS and all required subdomains have been verified. Restrict firewall ingress to HTTPS and administrative access from approved networks. Do not expose the embedding service, SQLite, evidence directories, or worker process.

## 5. Encrypted backups and recovery

Configure `TRACEDF_BACKUP_DIR=/var/backups/trace-df`, the encryption key, and an approved retention period in `backup.env`. Install and enable the supplied timer:

```sh
sudo cp /opt/trace-df/minor/deploy/tracedf-backup.service /opt/trace-df/minor/deploy/tracedf-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now tracedf-backup.timer
sudo systemctl start tracedf-backup.service
sudo systemctl status tracedf-backup.service
```

The service creates an encrypted database/evidence bundle and verifies its integrity. Copy completed backups to a separate institution-controlled, access-restricted storage system; local backup files alone do not protect against host loss or ransomware. Retention/deletion policy must be approved by the institution.

Perform a recovery drill on a clean, isolated host: recover the escrowed key; verify the backup; restore into a new staging directory; check database integrity, evidence fingerprints, custody-chain validity, user/case permissions and representative processing results; then record the operator, timestamps, backup ID, results and recovery duration. Do not overwrite the live data directory during a drill. Live cutover requires a maintenance window, a verified rollback plan and explicit approval.

## 6. Key escrow commands

From the application root, using a protected terminal and a passphrase supplied by a password manager:

```sh
/opt/trace-df/.venv/bin/flask --app minor:create_app create-key-escrow --key-id evidence-key-2026 --output /secure/offline/trace-df-key-escrow.json
/opt/trace-df/.venv/bin/flask --app minor:create_app recover-key-escrow /secure/offline/trace-df-key-escrow.json --output /secure/recovery/evidence-key.txt
```

The passphrase must be at least 16 characters. Keep the bundle and passphrase in separate control domains. Validate recovery in a separate environment and never print or paste recovered key material into a ticket, chat or shell command.

## 7. External audit anchoring receiver contract

Configure `TRACEDF_AUDIT_ANCHOR_URL` to a separately administered HTTPS receiver and `TRACEDF_AUDIT_ANCHOR_HMAC_KEY` to a high-entropy shared secret provisioned out of band. The receiver must:

1. Require HTTPS and authenticate `X-TRACE-DF-Timestamp` and `X-TRACE-DF-Signature` as HMAC-SHA256 over `timestamp + "." + exact request body`.
2. Reject stale timestamps (recommended maximum skew five minutes), malformed payloads, invalid signatures and replay attempts.
3. Enforce idempotency on `Idempotency-Key` (the chain tip) and persist the canonical checkpoint in append-only or WORM storage controlled by a different administrator/account.
4. Return JSON containing the exact `chain_tip` it durably accepted and a receiver-generated receipt identifier/time.
5. Provide a separate read/verification procedure so an auditor can compare the locally stored receipt and checkpoint against the receiver's independent record.

Run `/opt/trace-df/.venv/bin/flask --app minor:create_app anchor-audit-chain` only after the receiver is independently deployed and tested. A successful HTTP response alone is not an independent trust anchor; verify receiver persistence and administrative separation.

## 8. Accessibility and release acceptance

Run the Playwright suite at desktop, tablet and mobile viewport sizes. In addition, manually verify with keyboard only and at least one screen reader supported by the target OS/browser (for example NVDA + Firefox on Windows):

- Skip link, logical heading order, landmarks and accessible names.
- Login, case creation, evidence upload, verification, findings, graph, timeline and Case Story workflows.
- Focus visibility, focus order, focus restoration after dialogs/navigation, Escape behavior and no keyboard traps.
- Screen-reader announcements for validation errors, processing state, upload completion, verification outcomes and async failures.
- Text resizing/200% zoom, high contrast/forced colors, reduced motion and 320px viewport without horizontal page overflow.
- Contrast of text, controls, focus indicators, badges, charts and disabled states against WCAG 2.2 AA requirements.

Record browser/OS/screen-reader versions, test operator, screenshots or recordings where policy permits, failures and remediation. Automated tests do not establish full accessibility conformance.

## 9. Independent security assessment

Before production use, commission an assessor independent of the implementation team. Provide a test environment and synthetic data. Scope must include authentication/session handling, RBAC and cross-case isolation, IDOR, upload/parser attack surface, archive bombs, decompression limits, path traversal, command execution, SSRF, SQL injection, CSRF/CORS, secrets/key management, backup restore, encryption, custody-chain tampering, report signature verification, audit anchoring, logging/PII leakage, dependency/container/host hardening and denial-of-service limits. Require a written report, severity-ranked findings, remediation evidence and retest sign-off. Do not test against live evidence without written authorization.

## 10. Operational monitoring

Forward systemd journal and Caddy logs to the institution's monitored logging platform. Alert on service restarts, queue age/failures, disk exhaustion, evidence encryption errors, failed logins/lockouts, custody verification failures, backup/verification failures, missing backup heartbeat, anchor failures and TLS certificate expiry. Logs must not contain passwords, bearer tokens, encryption keys, raw evidence contents or unnecessary personal data. Define an on-call owner, escalation path and incident preservation procedure.

## Release gate record

Production acceptance is not complete until the operator attaches actual results for: target-host service startup; parser isolation tests; semantic model retrieval test; WAV export; escrow recovery; independent receiver anchoring and receipt verification; backup restore drill; accessibility review; independent security assessment and remediation retest; TLS scan; monitoring/alert test. Mark each pass/fail with evidence and operator/date. A committed deployment recipe is not evidence that the target host has passed these tests.


## 11. Independently hosted audit anchor receiver

The reference receiver is in `deploy/audit_anchor_receiver.py`. It is an optional starting implementation, not a certified WORM service. Deploy it on a different host and administrative account from TRACE-DF. Use a dedicated virtual environment and install only reviewed, pinned Flask dependencies. Set:

- `ANCHOR_DB_PATH=/var/lib/trace-df-anchor/anchor.sqlite3`
- `ANCHOR_WRITE_HMAC_KEY` to the same high-entropy key provisioned to TRACE-DF as `TRACEDF_AUDIT_ANCHOR_HMAC_KEY`.
- `ANCHOR_READ_TOKEN` to an independent high-entropy read token.

Place it behind HTTPS. The configured TRACE-DF URL should end in `/v1/checkpoints`. A separate audit operator can verify a receipt with `GET /v1/checkpoints/<chain_tip>` and an Authorization bearer token. Export the receiver's append-only records to institutional WORM storage or a separately administered immutable object store; SQLite triggers only prevent ordinary SQL UPDATE/DELETE and do not protect against host/root administrators or disk replacement. Test duplicate idempotent submissions, stale timestamps, wrong signatures, tampered bodies, read authorization and restoration from the receiver's independent backup before relying on it.

The receiver must not share the TRACE-DF host, database administrator, credentials or backup failure domain. Its reference SQLite storage is not itself a certified WORM service.


## 12. Audit receiver systemd deployment

The receiver can terminate TLS itself for a private deployment, or run behind a separately hardened HTTPS reverse proxy. The following unit assumes TLS is terminated by a reverse proxy on the same host and that the reverse proxy forwards to loopback port 8100. Create a dedicated service account and directories; never run the receiver as root.

```sh
sudo useradd --system --home /nonexistent --shell /usr/sbin/nologin tracedf-anchor
sudo install -d -o tracedf-anchor -g tracedf-anchor -m 0700 /var/lib/trace-df-anchor
sudo install -d -o root -g tracedf-anchor -m 0750 /etc/trace-df-anchor
sudo install -o root -g tracedf-anchor -m 0640 anchor.env /etc/trace-df-anchor/anchor.env
sudo install -o root -g root -m 0644 deploy/tracedf-anchor.service /etc/systemd/system/tracedf-anchor.service
sudo systemctl daemon-reload
sudo systemctl enable --now tracedf-anchor.service
sudo systemctl status tracedf-anchor.service
```

Provision `ANCHOR_WRITE_HMAC_KEY`, `ANCHOR_READ_TOKEN`, and `ANCHOR_DB_PATH=/var/lib/trace-df-anchor/anchor.sqlite3` in the root-managed environment file. Protect the reverse-proxy configuration and firewall. If using direct TLS, set both `ANCHOR_TLS_CERT` and `ANCHOR_TLS_KEY` to protected certificate paths and remove the proxy hop. Back up the receiver database independently and export receipts to institutional immutable storage; this unit is not WORM.

