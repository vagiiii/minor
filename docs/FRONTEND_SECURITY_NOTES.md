# TRACE-DF — Frontend Security and Integration Baseline

**Scope:** React/TypeScript frontend with a development integration to the current Python/Flask API.
**Status:** Development-only. This document is not a security certification and does not approve the prototype for handling live investigations.

## 1. Investigator access — what is and is not implemented

- The login page uses investigator ID and password fields and calls `POST /api/auth/login`; demo profile selection is not exposed on this connected login screen.
- The backend verifies Argon2id password hashes and returns an expiring bearer token. The frontend immediately validates the session against protected API routes and retrieves the authoritative username and role from `GET /api/me`.
- Tokens are stored only in JavaScript memory, expire after eight hours for password login, and can be revoked by signing out (current token) or the administrator CLI (all tokens for a username). CLI-provisioned legacy bearer tokens have a configurable expiry. There is no refresh flow, MFA or institutional identity-provider integration.
- The displayed identity and role are taken from the backend response; users cannot choose a role in the connected login flow.
- The token remains in JavaScript memory only. It is not written to localStorage, sessionStorage, URL parameters or application logs, and is cleared on sign-out or page reload.
- React route protection is only a user-interface convenience. All access control must be enforced by the Flask API on every request.

## 2. Evidence and forensic-data boundary

- **Demo mode:** evidence drafts contain metadata only and remain in volatile memory. File bytes are not read, copied, hashed or uploaded.
- **Connected development mode:** the selected file is sent to the Flask multipart upload route for server-side acquisition. The current backend identifies file content, calculates SHA-256, stores the original in its quarantine directory as read-only, and records acquisition/quarantine custody events.
- The frontend applies a 512 MiB client-side size ceiling for the current development configuration. This is a usability guard only; server limits and content inspection remain authoritative.
- Evidence SHA-256 is shown only when returned by the server. The browser does not calculate or claim an authoritative digest.
- Integrity re-checks call the Flask verification endpoint. The server returns verified, tampered or missing status; UI status must be treated as a server result, not a client conclusion.
- Do not upload real or confidential evidence to the development deployment. Use synthetic/training files until the backend threat model, deployment hardening, access review and evidence-handling approval are complete.

## 3. Browser-side protections

- Demo case examples use tab-scoped sessionStorage; this is browser-accessible and is not a secure vault.
- Evidence draft records are in memory only and disappear when the page reloads or the user signs out.
- Stored/demo inputs are shape-checked, length-bounded and capped before being accepted by the UI.
- React renders user-provided strings as text. Do not add `dangerouslySetInnerHTML`, evaluate strings as code, or render uploaded HTML/SVG as active content.
- Do not place credentials or evidence bytes in browser storage, URLs, analytics, client logs or error telemetry.
- Canvas animation has no network access or telemetry, pauses off-screen/when the tab is hidden, and respects reduced-motion settings.

## 4. Backend security gates before real-evidence use

1. **Identity and authorisation:** integrate a managed institutional identity provider/MFA; verify all token expiry/revocation, role checks and per-case ACLs under concurrency and deployment conditions.
2. **Upload boundary:** server-side request limits, strict allow-listed formats, magic-byte inspection, generated storage names, path-traversal protection, quarantine, atomic writes and failure cleanup.
3. **Forensic processing isolation:** parsers in restricted workers with least privilege, resource/time limits, no unnecessary network access and hostile-file handling.
4. **Evidence integrity and custody:** server-calculated digests, hash-linked custody events, actor identity, trusted timestamps, database-enforced append-only controls, independent verification and documented preservation. The current implementation serializes hash-chain appends but does not make the SQLite event table immutable against a database administrator or filesystem-level modification.
5. **Transport and deployment:** HTTPS, restrictive CORS, security headers/CSP, secure secret management, hardened runtime configuration and CSRF protection if cookie sessions are introduced.
6. **Data governance:** encryption at rest, access logging, retention/deletion policy, backup/restore tests, redaction of secrets and sensitive metadata from logs.
7. **AI and reporting:** treat evidence/retrieved content as untrusted, isolate prompt context, validate structured outputs, require investigator review, and prevent untrusted HTML or scripts in previews/exports.

## 5. Integration rules

- The backend is the source of truth for case IDs, permissions, evidence names/metadata, digests, integrity state, processing status, artifacts, activity, custody, findings and reports.
- Do not enable local edits to API-backed records when the matching server mutation endpoint does not exist.
- Surface 401, 403, validation, conflict, size-limit, rate-limit, timeout and service-unavailable responses without leaking private server details.
- Add tests for unauthorised access, malformed API data, storage failures, oversize/invalid metadata, keyboard use and reduced motion.

## 6. Release gate

The current build is a dual-mode academic development interface. Demo mode uses synthetic records; connected mode can read cases/evidence, create cases, upload evidence and request integrity verification through the current Flask API. A real-evidence pilot requires a separate threat model, identity/ACL implementation, backend security review, integration tests, deployment review and explicit project approval.

## 9. Case-level authorization implementation — 16 December 2026

The integration branch now includes a `case_members` relationship. New cases grant membership to their creator. Existing cases are backfilled to their creator where that creator still exists in the users table; no blanket access is granted to all existing users. Administrators can assign and remove members through the case-members API. Non-admin case/evidence/processing/finding/report/historical-link routes resolve the owning case and require membership. Case, evidence and processing collection endpoints are scoped to membership; the global custody-chain verification endpoint is administrator-only.

Regression tests cover an unassigned investigator's inability to read a case, its activity/manifest, evidence, processing runs and artifacts; membership assignment/removal; and role restrictions on membership administration. These tests must pass in CI before this change is accepted.

This is an application-level authorization improvement, not a complete production identity system. Bearer tokens are still provisioned through the CLI, have no expiry/revocation, and are not bound to MFA or a managed identity provider. Database migration/backup and concurrency behaviour still need operational verification.


## 10. Verified identity and token lifecycle implementation — 16 December 2026

Connected sessions now retrieve the username and role from the protected `/api/me` endpoint. The frontend no longer sends a user-entered display name or role as identity. New CLI-created bearer tokens default to a 12-hour expiry (configurable between 1 and 720 hours); the database stores only token hashes, and administrators can revoke every token for a username with the `revoke-token` CLI command. Existing schema installations receive expiry/revocation columns; legacy tokens are assigned a 12-hour expiry based on their original creation timestamp. Backend regression tests cover verified identity, expiry and revocation. This is not a substitute for managed SSO/MFA or a browser password-login/refresh flow.


## 10. Password login and current acceptance coverage — 17 December 2026

The connected login UI now authenticates with investigator ID and password. The Flask backend uses Argon2id password hashes, issues an eight-hour bearer token, exposes the verified identity through `/api/me`, and revokes the current token on logout. This does not provide MFA, refresh tokens, managed SSO, account lockout or production identity governance.

The validation workflow provisions a disposable synthetic investigator in an isolated runner database and starts the Flask API and processing worker for the real-browser acceptance suite. The Playwright real-API scenario exercises password login, case creation, multipart evidence acquisition, server-side integrity verification and background processing. The same suite retains mocked UI tests for isolated frontend error/interaction cases. CI results must be inspected for the latest commit; a configured test is not evidence of a passing test until its run completes.

Keyboard focus styling covers buttons, inputs, selects, textareas, links and explicit tabindex targets, including forced-colour mode. Reduced-motion preferences are respected. Automated browser checks are a smoke test only: screen-reader announcements, meaningful heading structure, modal focus management, zoom/reflow and manual assistive-technology testing remain required before Phase 1 accessibility acceptance.

## 11. Custody-chain concurrency and limitations — 17 December 2026

Custody appends acquire a SQLite `BEGIN IMMEDIATE` write transaction before reading the previous event hash, serializing concurrent appends across the API and worker processes that share the same database. A process-local thread lock is also retained. This is a tamper-evident hash chain, not a digitally signed or externally anchored log; a privileged database/file administrator could rewrite the database and recompute the chain. Trusted timestamping, external anchoring, signed event identities, independent backups and restore verification remain production-hardening requirements.


## 12. Accessibility and parser hardening update — 17 December 2026

The authenticated shell now provides a keyboard-visible skip-to-main-content link, a named investigator navigation landmark and a focusable main landmark. Mobile navigation supports Escape dismissal and restores focus to its trigger. Visible focus indicators include forced-colour mode; reduced-motion preferences are respected. CI includes responsive viewport, keyboard navigation, login-label, heading, alert and skip-link assertions.

These are automated accessibility checks, not a WCAG conformance certification. Manual screen-reader review (NVDA/Firefox or Chrome and VoiceOver/Safari where available), zoom/reflow, contrast in all states, and review of complex modal/dialog focus behaviour remain required before a human accessibility sign-off. A CI pass cannot substitute for that review.

The video metadata adapter now constrains FFprobe probe size, analysis duration, allocation and selected output fields, with a wall-clock timeout and output-size cap. In-process MediaInfo and Mutagen parsing are deliberately disabled for untrusted audio/video because those adapters do not expose a reliable parser timeout. Audio/video metadata is extracted only through FFprobe with shell-free invocation, bounded probe size, bounded allocation, capped stream count, bounded output and a wall-clock timeout; if FFprobe is unavailable, the parser fails closed and records a limitation. EXIF and GPS tag enumeration is capped. This trades some format coverage for safer handling in the current API/worker architecture.

No real evidence should be used in this development environment. Parser isolation, operating-system resource quotas, malware scanning policy, immutable evidence storage, external custody anchoring and deployment security remain separate pre-production controls.


## 13. Phase 4 evidence-dialog and report-export acceptance — 19 December 2026

The evidence acquisition dialog now has an explicit keyboard focus boundary. Opening it moves focus to the first available control; Tab and Shift+Tab are kept within the dialog; Escape dismisses it only when an upload is not active; and closing it returns focus to the button that opened it. The Playwright regression test exercises the focus entry, forward and reverse tab boundary, Escape dismissal and focus restoration. This does not establish screen-reader conformance or correct announcements in every assistive technology.

The live Flask reviewer acceptance test validates that reviewer access is denied before case membership, then exercises explicit membership assignment, source-linked finding creation and submission, reviewer decision persistence, and Markdown, JSON, PDF and DOCX report exports. Export assertions validate attachment disposition and filename, `X-Content-Type-Options: nosniff`, content type, non-empty payloads, Markdown report/evidence references, JSON report/case identifiers, PDF file signature and DOCX ZIP signature.

The latest Phase 4 CI run (GitHub Actions run 50358252953, commit `316211c9b9ebfbb29d6e64805ecd07a838381eff`) completed successfully for backend tests, frontend typecheck/production build/end-to-end tests, and repository documentation validation. A successful CI run demonstrates only the checks encoded in that workflow.

**Remaining human and operational gates:** manual NVDA/VoiceOver testing and review of announcements/landmarks; zoom/reflow and contrast review across application states; independent security review; deployment rehearsal covering persistent volumes, worker restart, backup/restore, migrations and rollback; and explicit project-team review of PR #4. Do not treat these as completed by CI. Continue to use synthetic training evidence only. The application is not certified production-ready.


## 5. Parser execution boundary (implementation baseline)

- API-side inline parser execution is disabled by default. Requests to the synchronous processing endpoint are rejected unless the explicit test-only `ALLOW_INLINE_PROCESSING` switch is enabled. The connected frontend submits durable jobs to `/api/processing/enqueue`.
- The worker runs as a separate Compose service with no network, a read-only root filesystem, read-only evidence volume, dropped Linux capabilities, no-new-privileges, PID/memory/CPU container ceilings, and a bounded non-executable temporary filesystem.
- Worker startup applies Linux process limits for CPU time, address space, file size, open descriptors and disables core dumps. Each parser call has a wall-clock alarm deadline. If OS resource limits or the timeout mechanism cannot be enforced, worker startup/job execution fails closed.
- These controls are defense in depth, not a complete syscall sandbox. A production deployment must add and independently validate a seccomp/AppArmor/SELinux profile and a dedicated disposable per-job container boundary before processing hostile live evidence.

## 6. Report integrity and signing

- Every generated report snapshot includes a canonical SHA-256 digest. The authenticated report-integrity endpoint recomputes the digest and detects content modification.
- Optional HMAC-SHA-256 authentication is enabled only when `TRACEDF_REPORT_SIGNING_KEY` is provisioned out of band. `TRACEDF_REPORT_SIGNING_KEY_ID` identifies the configured key version.
- HMAC is not a public-key digital signature and does not provide non-repudiation. Do not describe unsigned reports as signed. Key rotation and external trust/verification remain deployment responsibilities.
- Never put a signing secret in source control, frontend configuration, logs or report content.

## 7. Encryption and storage boundary

- The current application stores evidence and SQLite data on mounted volumes. It does not implement application-layer encryption or key rotation.
- Use encrypted host/volume storage and TLS termination at a trusted reverse proxy in any deployment. The current Compose port is loopback-bound; it is not an internet-facing TLS configuration.
- A production KMS/HSM integration, envelope encryption, key rotation/revocation, restore drills and immutable/external audit anchoring remain release blockers. No claim of encryption-at-rest or immutable evidence storage is made by this development baseline.
