# TRACE-DF — Frontend Security and Integration Baseline

**Scope:** React/TypeScript frontend with a development integration to the current Python/Flask API.
**Status:** Development-only. This document is not a security certification and does not approve the prototype for handling live investigations.

## 1. Investigator access — what is and is not implemented

- The login page has two explicit paths: a selectable **demo profile** and a **connected Flask bearer-token** session.
- Demo profiles are presentation fixtures, not department accounts. They do not authenticate a person.
- Connected access sends a bearer token to the backend. The frontend validates it by calling protected case/evidence list endpoints after a health check.
- The Flask API exposes a protected `/api/me` endpoint returning the database-verified username and role. Tokens are provisioned through the CLI, expire after a configurable lifetime (12 hours by default), and can be revoked by username through the administrator CLI. There is still no username/password login, refresh flow, MFA, or institutional identity-provider integration.
- A connected-session display name and role label are supplied by the user in the UI. They are **not server-verified identity claims**. Do not describe this as completed department-wide user account login.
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
4. **Evidence integrity and custody:** server-calculated digests, append-only custody events, actor identity, trusted timestamps, concurrency controls, independent verification and documented preservation.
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
