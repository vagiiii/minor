# TRACE-DF independent security review package

**Status:** review preparation; not an independent assessment or certification.  
**Evidence policy:** use synthetic fixtures only until the review owner approves the deployment boundary.

## Review objective

Obtain an independent, documented assessment of TRACE-DF's application, parser worker, evidence lifecycle, audit provenance, authentication, report integrity, deployment configuration and recovery procedures. The reviewer must have access to the exact commit, reproducible test output, configuration with secrets removed, threat model and residual-risk register.

## Review baseline

- Repository: `vagiiii/minor`
- Review branch: `work/trace-df-auth-and-ux`
- Scope: React/Vite/TypeScript client; Flask API; SQLite database; evidence quarantine and AES-GCM storage; processing worker; custody hash chain; findings/reviewer workflow; report generation/export; Compose deployment.
- Evidence files used in review: synthetic fixtures only.
- Do not treat GitHub Actions success as penetration testing, forensic admissibility, production certification or proof of secure deployment.

## Security control inventory and evidence required

| Domain | Implemented controls to inspect | Evidence the independent reviewer must collect |
|---|---|---|
| Authentication | Argon2 password hashes, expiring bearer tokens, revocation, lockout, account disable | Password policy review, brute-force/rate-limit tests, token expiry/revocation tests, session handling and privilege escalation tests |
| Authorization | Role checks and case membership checks | Full route-by-route access matrix for admin/investigator/reviewer; IDOR and cross-case access tests |
| Evidence acquisition | Streaming size limits, quarantine staging, content identification, hashes, fsync, atomic move and read-only mode | Malformed/malicious corpus results, path traversal/symlink tests, upload interruption and cleanup evidence |
| Encryption | AES-256-GCM file format; optional fail-closed required-encryption setting; legacy migration command | Key generation/storage controls, rotation and recovery design, wrong-key/tamper tests, plaintext leakage review, encrypted DB decision |
| Parser isolation | Separate worker; network-disabled Compose service; read-only root and evidence mount; dropped capabilities; no-new-privileges; resource ceilings and timeouts | Confirm runtime effective seccomp profile, add/validate syscall confinement, prove per-job isolation, test parser escape and resource exhaustion |
| Evidence integrity | Acquisition fingerprints and repeat verification | Mutation, deletion, replacement, rollback and storage-admin compromise scenarios; external immutable anchoring decision |
| Audit integrity | Canonical hash-linked custody events and chain verifier | Concurrent writer tests, event coverage map, tamper/reorder/delete tests, export/retention and independent anchoring |
| Report integrity | SHA-256 snapshot digest and optional HMAC-SHA-256 | Key custody, rotation, verification availability, export consistency; determine institutional requirement for asymmetric signatures |
| Processing | Durable queue, worker recovery, bounded parser outputs and provenance-linked artifacts | Crash/restart, duplicate processing, concurrency, timeout, partial DB write and evidence-to-artifact traceability |
| Analyst assistance | Read-only agent workflows, source-linked observations, explicit human review | Prompt-injection and untrusted-evidence tests; verify no unsupported attribution or autonomous evidentiary conclusions |
| Client/API | Typed client and server-side pagination | OpenAPI/route parity, validation/error parity, permission parity, large/empty/invalid page behaviour |
| Deployment | Compose hardening, configurable CORS, security headers | TLS termination, secret manager, image/dependency scanning, logging redaction, monitoring, backup/restore and network exposure review |

## Required review activities

1. Pin and record the exact reviewed commit SHA, environment, tool versions and configuration.
2. Re-run backend tests, frontend typecheck/build, Playwright against the real Flask API and documentation checks.
3. Perform manual route authorization and cross-case access tests.
4. Review parser threat model and verify actual kernel/container confinement; source configuration alone is insufficient.
5. Test encryption authentication failures, key loss, key rotation rehearsal and recovery from backup.
6. Attempt evidence and custody tampering, including database/file mismatch and privileged-host compromise assumptions.
7. Review all report formats and analyst-generated text for source attribution, limitations and human-review state.
8. Exercise worker crash/restart, concurrent requests, backup/restore and storage-full conditions.
9. Run dependency, secret, static-analysis and dynamic application security scans using approved tools.
10. Record every finding with severity, affected component, reproduction steps, evidence, owner, remediation and retest result.

## Release-blocking residual risks known before assessment

- No independently validated syscall-level parser sandbox or disposable per-job isolation.
- No external WORM/immutable evidence store or independent custody-chain anchor.
- No managed KMS/HSM key lifecycle, tested rotation/recovery, or application-level database encryption.
- HMAC report authentication is symmetric and does not provide public-key non-repudiation.
- Production TLS, secret management, ingress rate limiting, monitoring and production database topology require deployment-specific implementation and verification.
- Backup/restore must be rehearsed with database and evidence in a consistent recovery set.
- Independent assessor findings may reveal additional vulnerabilities; do not predeclare a clean result.

## Reviewer sign-off

The independent reviewer should complete and sign a separate report containing:
- reviewer identity, qualifications, independence and assessment dates;
- exact commit SHA and environment;
- methods, tools and scope limitations;
- findings and severity rationale;
- remediation/retest status;
- residual-risk acceptance owner and date;
- explicit conclusion limited to the assessed build and configuration.

**No reviewer signature, pass result or security certification is implied by this package.**
