# TRACE-DF — Frontend Security Baseline

**Scope:** React/TypeScript frontend prototype.
**Status:** Defensive UI controls only. This document is not a security certification and does not make the current prototype suitable for real investigations.

## 1. Safe-use boundary

- Use synthetic training data only. Do not enter real case names, personal information, credentials, confidential notes or actual evidence details.
- The frontend is not authenticated and has no server-side authorisation. Hiding a button or route in React is never an access-control boundary.
- The evidence picker is a UI preview only. The frontend does not read file bytes, upload files, calculate authoritative hashes, run parsers or write custody records.
- Graph nodes, findings, reports, timestamps and hashes in the prototype are illustrative fixtures. They must never be presented as an examination result.

## 2. Frontend protections in this phase

- User-created case examples use sessionStorage, not persistent localStorage; this remains browser-accessible and is not a secure vault.
- Evidence metadata drafts are kept in volatile in-memory state and are cleared when the page is fully reloaded.
- Stored/demo inputs are shape-checked, length-bounded and capped before being accepted by the UI.
- React renders user-provided strings as text. Do not add dangerouslySetInnerHTML, evaluate strings as code, or render uploaded HTML/SVG as active content.
- No bearer token, password, API key or session credential is present in frontend source or browser storage.
- Decorative canvas animation has no network access or telemetry, keeps pointer coordinates in memory, pauses when the document is hidden/off-screen, and observes reduced-motion settings.
- The UI clearly labels synthetic fixtures and backend-dependent actions rather than simulating successful forensic operations.

## 3. Mandatory backend security gates before integration or real evidence

1. **Authentication and authorisation:** secure login/session lifecycle, expiry/revocation, role checks and per-case access control on every protected endpoint.
2. **Upload boundary:** server-side size limits, allow-listed formats, content/magic-byte inspection, generated storage names, path-traversal protection, quarantine, atomic writes and failure cleanup.
3. **Forensic processing isolation:** execute parsers in restricted workers with least privilege, resource/time limits, no unnecessary network access and safe handling of malformed or hostile files.
4. **Evidence integrity and custody:** server-calculated digests, immutable/append-only custody events, actor identity, trusted timestamps, concurrency controls and independent verification.
5. **Transport and deployment:** HTTPS, restrictive CORS, CSRF protection where cookie sessions are used, security headers/CSP, secure secret management and hardened runtime configuration.
6. **Data governance:** encryption at rest, access logging, retention/deletion policy, backup/restore tests, redaction of secrets and sensitive evidence metadata from logs.
7. **AI and reporting:** treat evidence and retrieved content as untrusted input, isolate prompt context, validate structured outputs, require investigator review, and prevent untrusted HTML or script execution in report previews/exports.

## 4. Frontend integration rules

- The backend is the source of truth for case IDs, permissions, evidence names/metadata, SHA-256 digests, integrity state, processing status, artifacts, timeline events, graph provenance, findings, report state and custody history.
- Never store bearer tokens in localStorage or sessionStorage. Follow the agreed authentication design; keep secrets out of source maps, logs and error messages.
- Never calculate a browser digest and label the result as verified evidence.
- Never use file names, MIME type reported by the browser or client-side validation as proof that a file is safe.
- Surface 401, 403, validation, conflict, rate-limit, timeout and service-unavailable responses without leaking private backend details.
- Add automated tests for unauthorised access states, malformed API data, storage failures, oversize/invalid metadata, keyboard use and reduced motion.

## 5. Release gate

The frontend can be demonstrated only as a synthetic-data prototype. A real-evidence pilot requires a separate threat model, backend security review, integration tests, deployment review and explicit approval from the project team.
