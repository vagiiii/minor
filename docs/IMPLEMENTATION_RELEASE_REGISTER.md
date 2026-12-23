# TRACE-DF implementation and release-readiness register

**Purpose:** track implementation separately from evidence-based verification. A code change is not considered verified until the consolidated acceptance pass has completed against the exact branch head.

## Implementation-first policy

- Work on `work/trace-df-auth-and-ux`; do not modify `main`.
- Do not merge the draft pull request until the team approves.
- Add regression tests with implementation, but defer the full CI and runtime acceptance pass until the implementation batch is ready.
- Use synthetic evidence only until independent security and deployment approval.

## Current implementation register

| # | Area | Implementation state | Remaining implementation / boundary |
|---:|---|---|---|
| 1 | Playwright timeline regression | Connected timeline parsed-event count test passed in the consolidated real-backend Playwright suite on `4cddf6e759a7bfd961c6e621467b5c7e59fbcc3f` | Re-run if timeline processing or fixtures change. |
| 2 | CI workflow | Exact branch head `4cddf6e759a7bfd961c6e621467b5c7e59fbcc3f` passed all three required jobs in run `51313656120`: backend 127 passed, frontend typecheck/build passed, Playwright 24 passed, documentation checks passed | This is CI evidence for this commit only; runtime, security and institutional acceptance remain separate. |
| 3 | Local synchronization | Branch remains the source of implementation commits | No local pull instruction until exact latest-head CI is green. |
| 4 | API contract | Pagination, auth, evidence, processing, findings and reports endpoints exist | Complete systematic frontend/backend parity review and edge-case tests. |
| 5 | Workflow acceptance | Real Flask Playwright suite passed investigator vertical slice, reviewer finding decision, report generation and MD/JSON/PDF/DOCX exports | Broader operational acceptance, revision-path scenarios and institutional sign-off remain. |
| 6 | Parser isolation | API inline processing is disabled by default; worker has no network, read-only root/evidence, dropped capabilities, no-new-privileges, container CPU/memory/PID ceilings, OS rlimits and parser wall-clock deadline | Add and validate a syscall confinement profile (seccomp/AppArmor/SELinux) and disposable per-job container boundary before hostile live evidence. |
| 7 | Upload protection | Quarantine staging, streaming size cap, content identification, digesting, fsync, atomic move, read-only permissions and cleanup are implemented | Complete malicious-file corpus testing and verify all error/cleanup paths. |
| 8 | Encryption/key management | Evidence files support streaming AES-256-GCM encryption at rest; encrypted uploads and legacy `encrypt-existing-evidence` migration preserve plaintext acquisition hashes; startup can fail closed when encryption is required | Key rotation, envelope/KMS/HSM lifecycle, recovery/escrow drills and database encryption are not implemented. Key loss means encrypted evidence is unrecoverable; back up keys separately and securely. |
| 9 | Evidence storage integrity | SHA-256 acquisition and re-verification, read-only file mode, custody events | External immutable/WORM storage or independently controlled anchoring is not implemented. Host/root compromise remains in scope. |
| 10 | Audit integrity | Canonical hash chain, serialized SQLite append, chain verifier and tamper regression test | External anchoring, independent export/retention and complete access-event coverage remain unimplemented. |
| 11 | Authentication | Argon2 password hashing, expiring bearer tokens, revocation, role/case membership checks, failed-login lockout and disable/enable CLI controls | MFA/SSO, administrative audit events and production rate-limiting at ingress remain deployment work. |
| 12 | Report authenticity | Report snapshots include SHA-256 integrity metadata and optional HMAC-SHA-256; wrong/undersized key verification now explicitly returns `signature_valid: false` | HMAC is not a public-key digital signature or non-repudiation. Public-key signing, trust distribution and key lifecycle require a defined institutional policy. |
| 13 | Independent security review | `docs/INDEPENDENT_SECURITY_REVIEW_PACKAGE.md` defines scope, evidence, test activities and known residual risks | Requires an independent qualified reviewer; cannot be self-certified by implementation. |
| 14 | Findings/reports pagination | Server-side pagination exists | Large-dataset, invalid-parameter, empty-page and UI interaction acceptance remains. |
| 15 | Timeline pagination | Server-side pagination and connected parsed-event timeline E2E passed in the 24-test real-backend Playwright suite | Larger production datasets and additional boundary scenarios remain. |
| 16 | Graph/correlation bounds | Query/output caps and truncation metadata exist | Validate all worst-case paths and ensure UI presents truncation clearly. |
| 17 | Large-result UI | Existing bounded views and pagination controls | Responsive and accessibility acceptance with large datasets remains. |
| 18 | Source-linked observations | Findings enforce evidence references and source rationale; artifact references are validated | Audit every analyst-assist observation path for inspectable provenance. |
| 19 | Human review | Real Flask reviewer acceptance passed source-linked finding submission, reviewer decision and report export; case-membership denial before assignment is tested | Complete revision-request/rework loop and broader permission matrix remain. |
| 20 | Forensic safeguards | Agent tasks are read-only and reports separate accepted findings from observations; report limitations are explicit | Review every user-facing summary/export for unsupported attribution or conclusion language. |
| 21 | Runtime acceptance | Compose API and isolated worker services exist | Full integrated runtime acceptance remains. |
| 22 | Database/concurrency | SQLite transactions and serialized job claims exist | Production multi-user database choice, load/concurrency, migrations and recovery review remain. |
| 23 | Backup/recovery | Encrypted backup bundle utility, SQLite online snapshot, SHA-256 manifest verification, wrong-key rejection, staged restore, automated round-trip tests, and no-cost runbook are implemented | Latest backend CI passed the backup tests; an operator-run restore drill on the target demonstration machine remains. Scheduling, live cutover and off-host media custody are manual. |
| 24 | Deployment security | Worker has network restrictions, read-only root, dropped capabilities, resource limits, disposable parser child processes and a dedicated seccomp profile; local evidence encryption is supported when a key is configured | Seccomp loading must be validated on the actual container host. No managed secrets, central monitoring, independent WORM store, transparent SQLite encryption or production TLS deployment is claimed. |
| 25 | Final release review | No-cost security self-assessment and residual-risk documentation added | Integrated runtime acceptance on the demonstration host and independent assessment remain external validation tasks; academic demo readiness is distinct from production readiness. |

## Parser worker configuration

The worker reads these environment settings (defaults shown):
- `TRACEDF_WORKER_CPU_SECONDS=300`
- `TRACEDF_WORKER_MEMORY_BYTES=805306368`
- `TRACEDF_WORKER_FILE_BYTES=67108864`
- `TRACEDF_WORKER_OPEN_FILES=64`
- `TRACEDF_PARSER_TIMEOUT_SECONDS=120`

The Linux worker refuses startup if OS resource-limit support is unavailable. The timeout wrapper requires the worker main thread and SIGALRM support. These are defense-in-depth controls and do not replace syscall sandboxing.

## Report integrity configuration

- `TRACEDF_REPORT_SIGNING_KEY`: optional high-entropy secret of at least 32 bytes, supplied out of band.
- `TRACEDF_REPORT_SIGNING_KEY_ID`: optional key-version identifier.
- Without a key, the report contains a SHA-256 snapshot digest but is unsigned.
- With a key, HMAC-SHA-256 verification is available to deployments possessing that secret. This is not a digital signature and does not establish non-repudiation.

## External release blockers

1. Independent security assessment and documented disposition of findings.
2. Production TLS and secret-management deployment.
3. Evidence/database key lifecycle, database encryption and tested key rotation/recovery.
4. Immutable or independently anchored evidence and audit storage.
5. Syscall confinement profile and per-job parser isolation for hostile evidence.
6. Backup/restore and multi-user runtime drills.
7. Consolidated green CI and integrated investigator/reviewer acceptance.

**No production-readiness, forensic admissibility or independent security certification is claimed by this document.**
