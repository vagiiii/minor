# TRACE-DF — Backend implementation audit

**Audit basis:** source present on repository main at commit c107b7a4893a8b1537c793ac3dc391d06005dc07 (12 December 2026 repository update). This is a source review, not a security certification or a runtime test report.

## 1. Executive summary

Vaidika has pushed an initial **Python + Flask** backend. This supersedes the earlier Java/Spring Boot assumption in the team planning. The backend is meaningful initial implementation code, not merely a scaffold: it has an app factory, SQLite schema, bearer-token role checks, case endpoints, evidence upload/quarantine, server-side SHA-256 calculation and re-verification, hash-linked custody events, deterministic text processing, artifact records, and timeline/correlation/relationship endpoints.

It is not yet a complete TRACE-DF backend. The repository snapshot inspected did not contain a Python dependency manifest, backend automated tests or a backend CI job. A dependency/test foundation has been added on the frontend integration branch and must be validated against the combined repository state.

## 2. Source inventory on main

| File | Observed responsibility |
|---|---|
| __init__.py | Flask application factory, configuration, blueprint registration, health/errors, CORS headers, CLI user creation |
| auth.py | Bearer-token hashing/lookup, roles: admin/investigator/reviewer |
| db.py | SQLite schema, connection lifecycle, indexes |
| cases.py | Case create/list/read, status transitions, case manifest and activity |
| evidence.py | Multipart upload, content identification, quarantine, SHA-256, integrity re-check, evidence metadata and custody access |
| custody.py | Hash-linked custody events and chain verification |
| forensic.py | Magic-byte identification, UTF-8 text indicator extraction, ISO/syslog timestamp parsing |
| processing.py | Integrity-gated processing runs and artifact listing |
| analysis.py | Timeline, exact cross-evidence indicator correlation and evidence/indicator graph response |
| util.py | UTC timestamps, canonical JSON, SHA-256 helper and JSON error responses |

The backend code currently sits at the repository root as a Python package. It has not yet been moved into a dedicated backend/ directory.

## 3. Implemented behaviour verified by source inspection

### Authentication and roles
- User roles are admin, investigator, and reviewer.
- User creation is a Flask CLI command: flask --app PACKAGE:create_app create-user USERNAME ROLE.
- A random bearer token is generated once; only its SHA-256 hash is stored.
- Protected API calls require Authorization: Bearer TOKEN.
- The WRITE role tuple is investigator and admin; reviewers can use explicitly reviewer-enabled operations, including evidence integrity verification.

### Case management
- Case create/list/read endpoints exist.
- Status transitions are limited by a transition table: open → in_progress; in_progress → under_review; under_review → in_progress or closed; closed → archived; archived has no outgoing transition.
- Case manifest and case activity endpoints exist.
- General case edit, investigator assignment, pagination, per-case ACLs, team membership and a case-specific role model are not present.

### Evidence acquisition and integrity
- Upload is multipart at POST /api/evidence/upload using case_id and file.
- The application config sets a 512 MiB request limit and a 50 MiB text-processing limit.
- The uploaded file is streamed to a temporary path in the configured quarantine directory while SHA-256 is calculated.
- The backend identifies type from content/magic bytes, stores metadata, moves the file to its evidence ID path and attempts to mark the stored original read-only.
- Acquisition and quarantine custody events are appended.
- Integrity re-check reads the stored file again and compares it to the acquisition digest; result is verified, missing, or tampered.
- The STRICT_MIMES set contributes to extension-mismatch metadata; it is not a general file acceptance/rejection policy.

### Chain of custody
- Events include a previous event hash and a hash of the canonical event payload.
- A verification endpoint recomputes the sequence and reports validity.
- This is a hash-linked application log, **not blockchain**. No external anchoring, distributed consensus, trusted timestamping or digital signatures are implemented.
- The current Python thread lock is process-local. A multi-process/multi-worker deployment requires database-level transaction/locking design.

### Processing and analysis
- File-identification signatures include PNG, JPEG, PDF, ZIP containers, PE/ELF executables, PCAP/PCAPNG, EWF, SQLite and gzip.
- Supported UTF-8 text processing extracts regex-based IPv4, URL, email and 64-character SHA-256-like indicators.
- Timestamp extraction supports ISO-style timestamps and syslog-style month/day/time with explicit assumptions for timezone/year.
- Processing records profile, configuration, tool version, run status, limitations and artifacts.
- Processing performs an integrity check and refuses analysis when the digest no longer matches.
- Timeline and correlation are derived from the latest completed processing runs.
- Correlation is an exact indicator type/value match occurring in at least two evidence items, and its output explicitly requires review.
- The graph endpoint returns evidence nodes and shared-indicator nodes connected by contains edges.

## 4. Features not implemented

| Capability | Actual state |
|---|---|
| Browser login/logout, token refresh/revocation, password reset | Not implemented |
| Case assignment and case detail editing | Not implemented |
| Per-case access control and ownership policy | Not implemented |
| User administration API | CLI create-user only |
| Disk-image parsing | MBR/GPT partition tables with CRC checks; bounded NTFS/FAT/exFAT/ext boot/superblock geometry only; no filesystem traversal/recovery |
| Memory forensics with Volatility 3 | Not implemented |
| PCAP/PCAPNG parsing | Classic PCAP and bounded PCAPNG Ethernet Enhanced Packet Blocks; no stream reassembly or payload decoding |
| UTF-16 / broad structured log parsing | Not implemented in current deterministic parser |
| Background job queue, worker, cancellation and retry | Not implemented; current processing endpoint executes synchronously in the request |
| AI agent orchestration or LLM reasoning | Five deterministic read-only workflows plus optional constrained LLM synthesis; autonomous tool orchestration not implemented |
| Findings store, approvals/review workflow | Not implemented |
| Report composition, PDF/DOCX generation and export | Not implemented |
| Graph database or semantic entity resolution | Not implemented; SQLite-backed exact-indicator response only |
| Blockchain | Not implemented |
| Database migrations and production backup/restore | Not implemented |
| Production secrets management, TLS/reverse-proxy configuration, monitoring and deployment | Not implemented |
| Automated backend tests in the original main snapshot | Not present in the inspected tree; pytest foundation is added on the frontend branch |

## 5. Important engineering/security follow-ups

These are review items for the team to investigate and test before real evidence is used:

1. **Transaction/concurrency:** case/evidence mutations and custody append should use explicit transaction boundaries. The process-local thread lock does not serialize writes across multiple worker processes.
2. **Upload failure cleanup:** upload should guarantee temporary-file cleanup and database rollback for every failure path, including storage and DB exceptions.
3. **Evidence ACLs:** all authenticated users can currently list/read all cases/evidence; case-level ownership/assignment and permission checks are not implemented.
4. **Token lifecycle:** tokens have no expiry, revocation or rotation API. Admin/user provisioning and token storage need a secure operational design.
5. **SQLite deployment limits:** SQLite is suitable for the first local prototype; production concurrency, access patterns and backup requirements need review before choosing the deployment database.
6. **Quarantine storage:** read-only file mode is helpful but is not a complete immutable storage guarantee. Add service-account separation, restrictive filesystem permissions, encryption, backups and monitored access.
7. **File-type policy:** content identification and filename extension mismatch are not malware scanning or safety validation. Define an explicit allow/deny policy and validate archives, decompression and resource-exhaustion risks.
8. **Processing safety:** keep parsers isolated from the API process as the toolchain expands; use time, memory, CPU and file-size limits. Add cancellation and job state only with a worker design.
9. **CORS and transport:** configure explicit allowed origins per environment and deploy behind HTTPS. Do not treat CORS as authentication.
10. **Audit semantics:** define event schema, actor identity, transaction coupling, retention, verification cadence and external trust anchors if required.
11. **API consistency:** publish an OpenAPI specification and tests for each route, DTO, status transition, response code and error path.
12. **Operational safety:** test restore, corrupted files, malformed inputs, oversized uploads, partial failures, concurrent uploads and permission-denied access using synthetic fixtures.

This audit identifies follow-up work; it does not establish that the implementation has been exploited or that any particular vulnerability has been confirmed.

## 6. Integration mismatches with the current React frontend

The frontend prototype uses browser-local records. It is not connected to Flask yet. The two sides currently disagree in several key places:

| Concern | Frontend demo | Flask backend |
|---|---|---|
| Case ID | TRC-2026-001 / TRC-LOCAL-001 | CASE-001 |
| Case statuses | Active, Processing, Review, Closed | open, in_progress, under_review, closed, archived |
| Case fields | name, owner, evidence | title, created_by, evidence_count |
| Evidence ID | TRC-EV-0024 / local draft ID | EVD-001 |
| Evidence statuses | Registered, Local draft — not uploaded | quarantined, verified, tampered, missing |
| Evidence acquisition | Metadata-only local draft | Multipart upload that computes digest and stores bytes |
| Auth | Local demo session; no token | Bearer token required |
| Graph types | Synthetic UI-specific node kinds | evidence and indicator nodes |
| Timeline | Static example events | ISO UTC events from parsed evidence artifacts |

Do not simply rename the frontend statuses to match the backend. Agree and document a mapping, API DTOs, and workflow rules. In particular, frontend case closure should follow backend status transitions rather than allow arbitrary state assignment.

## 7. Recommended next milestones

### Vaidika — Python backend
1. Confirm supported Python version and add runtime/dev dependency files.
2. Add pytest coverage for auth, case transitions, uploads, hashes, custody, processing, timeline/correlation/graph and failure paths.
3. Publish OpenAPI documentation from the actual route/response behaviour.
4. Add migrations, upload rollback/cleanup, explicit transactions and case-level permissions.
5. Add secure token lifecycle and configuration/secret management.
6. Design worker/job architecture before adding heavyweight parsers or AI.
7. Implement finding review and report services only after domain/API agreement.

### Vagisha — React frontend
1. Keep the demo UI visibly labelled until connected.
2. Build a typed API client for the actual Flask DTOs.
3. Replace browser-local case records with server list/create/read/status actions after auth is agreed.
4. Replace metadata-only evidence drafts with multipart upload and backend digest/custody states.
5. Implement graph and timeline from the real API output; preserve provenance and source links.
6. Add explicit loading/empty/error/forbidden states.

### Shared
1. Freeze TRACE-DF as the project name (or agree a different single name).
2. Review API_CONTRACT_DRAFT.md against the Flask endpoints and response schemas.
3. Agree auth/token handling and status mappings.
4. Build one vertical slice: create case → upload safe synthetic text → verify digest → process → inspect artifacts → timeline/graph.
5. Do not use real forensic evidence until the security and operational checklist is reviewed.


## Implementation correction — connected graph and parsed timeline (17 December 2026)

This section supersedes the earlier integration-mismatch table and recommendations in this audit where they state that the frontend graph/timeline are only fixtures or not connected.

- The case workspace now calls the authenticated `GET /api/graph?case_id=...` endpoint in connected mode. It renders the returned evidence/indicator nodes and exact-match edges; the demo graph is used only in demo mode. Loading, API errors and empty results are separate states.
- The case workspace now calls `GET /api/timeline?case_id=...` in connected mode. It renders parser-derived log events, UTC timestamps, evidence IDs, source filenames, source line numbers, processing run IDs, evidence SHA-256 digests and parser timestamp assumptions. The demo timeline remains separate.
- New Playwright acceptance tests cover connected graph nodes/edges and parser-derived timeline provenance.
- Backend analysis endpoints already have a regression test covering timeline, correlation and graph output.

These frontend changes and browser tests have been committed to `work/trace-df-auth-and-ux`; no fresh CI result for the new head has been observed yet. Do not mark this checkpoint fully verified until the complete workflow passes.

### Remaining integration gaps

1. Complete E2E coverage for finding creation, submission, reviewer decisions and report generation/export (backend coverage exists; browser acceptance coverage is incomplete).
2. Implement the remaining user-facing case closure checklist/sign-off rather than treating the status-confirmation dialog as a complete closure workflow.
3. Replace the placeholder custody and audit panels with the actual evidence custody and case activity APIs, retaining chain-verification results and event details.
4. Add large-result pagination/limits and accessible keyboard/screen-reader review to graph, timeline, findings and reports.
5. Resolve the two-commit base divergence only after inspecting the missing base commits and safely reconciling the branch. Keep PR #4 draft until all CI checks and review gates pass.


## 8. Superseding implementation audit — current integrated branch (22 December 2026)

This section supersedes the 12 December source snapshot and the 17 December integration-gap list above. Those earlier sections are retained as historical notes; they are not a description of current HEAD.

**Verified branch:** `work/trace-df-auth-and-ux`  
**Verified commit:** `77b1f3af1bbafd04313eec6c0334ce9ea2ee9d08`  
**Pull request:** #4, open, draft, unmerged.  
**CI:** GitHub Actions run [50487945019](https://github.com/vagiiii/minor/actions/runs/50487945019) completed successfully.

### Current integrated implementation verified from source and CI

- Password-based authentication, expiring/revocable bearer sessions, roles, case membership and membership-scoped access checks.
- Case creation/read/update, server lifecycle transitions, activity history, admin membership assignment/removal, server-side case search/filter/sort/pagination and closure readiness/acknowledgement checks.
- Quarantined multipart evidence upload, server-side SHA-256 acquisition digest, re-verification, custody history and hash-chain verification.
- Persisted processing jobs and runs, separate worker execution, interrupted-job recovery, source-linked artifacts and explicit parser limitations.
- Bounded supported-format metadata/indicator/timestamp parsing, media metadata extraction, bounded PDF/DOCX handling, classic PCAP/PCAPNG metadata and bounded disk/partition metadata. Unsupported formats remain explicitly unsupported.
- Connected graph and timeline, exact-match cross-evidence correlation, conflict review leads, curated historical-context candidates and investigator-reviewed links. Historical retrieval is lexical/contextual, not semantic GraphRAG; exact matches are not attribution.
- Persisted deterministic analyst-assist tasks, source-linked findings, submit/revise/reviewer decision workflow, persisted report snapshots and Markdown/JSON/PDF/DOCX exports.
- Connected React case/evidence/processing/intelligence/findings/report experiences; custody/activity views and responsive navigation.
- Automated backend, frontend, real-Flask browser acceptance, documentation and parser-hardening checks.

### Exact latest CI evidence

- Backend: **113 passed**, one warning; Python syntax check passed.
- Frontend: TypeScript check and production build passed; **23 Playwright scenarios passed**, including real Flask investigator/reviewer acceptance.
- Documentation/repository validation: passed.

### Superseded gaps

The earlier statements that authentication, case membership/ACLs, background jobs, findings/reviews, report exports, connected graph/timeline, or the user-facing closure checklist were absent are stale. The current source and tests include these capabilities.

### Remaining bounded development gaps and release gates

- Consistent pagination for large findings/report/graph/timeline result sets is not yet a complete user-facing workflow; case-register pagination is implemented. Several analysis and report queries use explicit result caps.
- Full investigator approval/annotation workflow for every analyst-assist observation is not implemented; analyst-assist remains deterministic/read-only and requires a human to create a source-linked finding.
- The system is not a production forensic deployment: parser sandboxing/hard OS quotas, encryption and key management, immutable/external evidence anchoring, robust multi-process database concurrency, institutional identity lifecycle, monitoring and disaster recovery require independent engineering.
- Manual NVDA/VoiceOver review, zoom/reflow/contrast review, independent security review, and backup/restore/migration/rollback deployment rehearsal remain human/operational sign-offs.
- Synthetic training evidence only. No claim of production readiness, evidence admissibility or digital-signature authenticity.

### Explicit scope exclusions retained

Full filesystem traversal/recovery, Volatility 3 memory analysis, EWF processing, packet reassembly/TCP stream reconstruction/payload decoding, semantic entity resolution/GraphRAG, autonomous forensic decisions and enterprise production infrastructure are not part of the accepted academic implementation scope. Do not add them as implied phase blockers.
