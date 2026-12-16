# TRACE-DF — API Contract and Integration Map

**Frontend owner:** Vagisha Goyal — React/TypeScript  
**Backend owner:** Vaidika Rai — Python/Flask  
**Status:** Integration draft based on source inspection of the Flask backend on main at commit c107b7a4893a8b1537c793ac3dc391d06005dc07.

This document distinguishes implemented Flask routes from proposed future routes. It is not an OpenAPI specification. Actual request validation, status codes and response DTOs must ultimately be captured in an OpenAPI document and verified by tests.

## 1. Current integration facts

- Backend: Flask application factory in the repository-root Python package.
- API prefix: /api (not /api/v1 currently).
- Database: SQLite.
- Authentication: Authorization: Bearer TOKEN.
- Token creation: Flask CLI command create-user USERNAME ROLE; there is no browser login, logout, refresh or token revocation endpoint.
- Roles: admin, investigator, reviewer.
- Backend case IDs are generated as CASE-001, etc.
- Backend statuses are open, in_progress, under_review, closed, archived.
- Most protected routes accept any authenticated role; write endpoints use role decorators. Case-specific ownership/ACL enforcement is not implemented.
- The frontend currently uses browser-local demo records and is not connected to the Flask API.

## 2. Implemented route inventory

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | /api/health | Public | Health check |
| POST | /api/cases | investigator/admin | Create case |
| GET | /api/cases | Authenticated | List cases |
| GET | /api/cases/{case_id} | Authenticated | Read case |
| PATCH | /api/cases/{case_id}/status | investigator/admin | Apply an allowed status transition |
| GET | /api/cases/{case_id}/manifest | Authenticated | Evidence manifest and manifest digest |
| GET | /api/cases/{case_id}/activity | Authenticated | Case custody/activity events |
| POST | /api/evidence/upload | investigator/admin | Multipart evidence upload using case_id and file |
| GET | /api/evidence | Authenticated | List evidence; optional case_id query |
| GET | /api/evidence/{evidence_id} | Authenticated | Read evidence metadata |
| POST | /api/evidence/{evidence_id}/verify | investigator/admin/reviewer | Re-hash stored original and record result |
| GET | /api/evidence/{evidence_id}/custody | Authenticated | Evidence custody history |
| POST | /api/processing | investigator/admin | Run a processing profile |
| GET | /api/processing | Authenticated | List processing runs; optional evidence_id |
| GET | /api/processing/{run_id} | Authenticated | Read processing run and artifact counts |
| GET | /api/artifacts?evidence_id=... | Authenticated | List artifacts for latest completed run of evidence |
| GET | /api/artifacts?run_id=... | Authenticated | List artifacts for a run |
| GET | /api/timeline?case_id=... | Authenticated | Timeline events from latest completed runs |
| GET | /api/correlation?case_id=... | Authenticated | Exact cross-evidence indicator matches |
| GET | /api/graph?case_id=... | Authenticated | Evidence/indicator nodes and edges |
| GET | /api/custody/verify | Authenticated | Verify current hash-linked custody sequence |

### Case DTO (current source shape)

The case response is based on the SQLite row with internal numeric id removed and computed evidence_count added. Fields include:
- case_id (for example CASE-001)
- title
- description
- status
- created_by
- created_at
- updated_at
- closed_at
- evidence_count

Create-case request currently accepts title (required, maximum 200 characters) and optional description. There is no assignment field.

### Evidence DTO (current source shape)

Evidence responses remove internal row ID and storage path, parse metadata_json into metadata, and include fields such as:
- evidence_id (for example EVD-001)
- case_id, original_name, size, sha256, mime
- classification, status, added_by, added_at
- last_verified_at, metadata

Upload uses multipart/form-data, not a JSON evidence object. Server-calculated hashes and returned verification state are authoritative; the browser must not calculate a digest and label it verified.

### Processing DTO (current source shape)

Processing request accepts:
- evidence_id (required)
- profile: identify, indicators, or full (default full)
- optional options.assume_timezone (default UTC)
- optional options.syslog_year

The processing route first re-checks integrity and refuses processing on mismatch. It executes synchronously in the request at present; no durable background worker, polling lifecycle, retry/cancel or queue exists.

### Analysis DTOs (current source shape)

- Timeline: case_id, timezone "UTC", count, events[]; each event includes timestamp, description, evidence reference, source file, line number, run ID, evidence SHA-256, parsing assumptions and format.
- Correlation: case_id, count, findings[]; each exact-match finding includes evidence refs, method, review-required status, limitations and occurrence details.
- Graph: case_id, nodes[], edges[], explanatory note. Current node types are evidence and indicator; edges are exact-match "contains" relationships.

## 3. Current status vocabulary and lifecycle

Backend case statuses are lowercase values:

    open -> in_progress -> under_review -> closed -> archived
                      ^         |
                      +---------+

More precisely:
- open can transition to in_progress.
- in_progress can transition to under_review.
- under_review can transition back to in_progress or to closed.
- closed can transition to archived.
- archived is terminal.

The frontend's current values (Active, Processing, Review, Closed) are local demo labels, not backend enums. Implement an explicit UI/DTO mapping only after the team agrees how processing status is represented, since the backend case lifecycle does not include a Processing case state.

Evidence status values in backend currently include quarantined, verified, tampered, and missing. A local metadata draft is not a backend evidence record.

## 4. Authentication and permissions — current gap

The backend supports token validation but does not currently expose an authentication API. An admin/developer creates a user through the Flask CLI; the plaintext token is printed once and only its hash is stored.

Before frontend integration, agree:
1. How the application obtains a development token safely.
2. How a production identity provider/login will be provided.
3. Expiry, revocation, rotation and storage rules for tokens.
4. What each role can do.
5. Whether cases/evidence need per-case membership/ownership checks.

Do not hardcode real bearer tokens in React, an environment file committed to Git, test fixtures or screenshots.

## 5. Required contract corrections before frontend integration

| Mismatch | Frontend demo | Backend | Integration decision |
|---|---|---|---|
| Case ID | TRC-2026-001 / TRC-LOCAL-001 | CASE-001 | Use server case ID; keep display ID separate if needed |
| Case name | name | title | Map through typed DTO |
| Case owner | owner | created_by; no assignment | Add assignment API later; don't infer owner from creator |
| Case evidence count | evidence | evidence_count | Use backend count |
| Case status | Active/Processing/Review/Closed | open/in_progress/under_review/closed/archived | Agree UI labels and allowed transitions |
| Evidence ID | TRC-EV-... | EVD-... | Use server evidence ID |
| Evidence status | Registered/local draft | quarantined/verified/tampered/missing | Display backend status and hash verification result |
| Evidence intake | Metadata-only local draft | Multipart upload | Replace local-only intake with real upload after auth |
| Graph | Synthetic UI-specific node kinds | evidence/indicator nodes | Add adapter and provenance-aware rendering |
| Timeline | Static example events | UTC parsed log events | Display backend timezone/assumptions and source references |

## 6. Proposed future contract work (not implemented routes)

These are requirements, not current endpoints. Confirm request/response DTOs and permissions before implementation.

| Capability | Proposed work | Owner |
|---|---|---|
| Auth | Login/session or identity-provider integration, logout/revocation, token rotation | Vaidika, with security review |
| Case update | PATCH case metadata; add investigator assignment/membership | Vaidika |
| Case listing | Filters, pagination, sorting and permitted-case scope | Vaidika |
| Evidence metadata | Capture acquisition source, collector, acquisition time, classification and notes in server DTO | Shared |
| Upload workflow | Progress, cancellation, retry and storage-failure semantics | Shared |
| Background processing | Queue, worker, durable state, polling/SSE, retry/cancel policy | Vaidika |
| Parser adapters | Supported formats, versions, safe isolation and limitations | Vaidika |
| Findings | Create/update, source references, investigator review decisions and history | Vaidika |
| Reports | Compose, version, render/export and status | Vaidika |
| AI tasks | Orchestration, input/output schema, provenance, status and human review | Shared |
| Audit | Filtering, event schema, retention, actor and case-level permissions | Shared |
| OpenAPI | Document every actual route/DTO/error/status and publish spec | Vaidika |

## 7. Integration sequence

1. Agree the project name and role/auth model.
2. Freeze case/evidence DTO mappings and status transitions from the actual Flask source.
3. Run the backend locally and verify a safe synthetic case create/read flow.
4. Implement a typed frontend API client and error/loading/forbidden states.
5. Integrate a vertical slice: list/create/read case.
6. Integrate evidence multipart upload, server digest, re-verification and custody.
7. Integrate processing runs and artifact details.
8. Integrate timeline and graph from backend-derived data.
9. Add findings, reports and AI only after those backend APIs exist.

## 8. Acceptance rules

- Backend is the source of truth for IDs, status, timestamps, hashes, processing results and custody events.
- Frontend never fabricates evidence verification, AI outputs, processing progress or report export success.
- Every relationship/finding retains evidence references, method and limitations.
- Protected endpoints validate identity and permissions on the server.
- Every endpoint has positive and negative tests and is described in OpenAPI.
- Development demonstrations use synthetic evidence only.
