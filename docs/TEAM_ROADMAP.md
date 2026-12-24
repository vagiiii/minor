# TRACE-DF — Two-Person Team Roadmap

**Frontend owner:** Vagisha Goyal  
**Backend owner:** Vaidika Rai  
**Stack:** React + TypeScript frontend; Python + Flask backend; SQLite

This roadmap divides the work so both people can develop in parallel without duplicating responsibilities or guessing each other's interfaces. It is a delivery checklist, not a calendar estimate. Complete and verify each milestone before treating its dependent integration as finished.

---

## Current implementation checkpoint — 17 December 2026

The working integration branch is `work/trace-df-auth-and-ux` in PR #4. The backend is Python/Flask + SQLite at the repository root; the frontend is React/TypeScript under `frontend/`. This dated checkpoint supersedes the older milestone action lists below where they conflict.

### Connected and implemented
- [x] Authenticated case access and membership-scoped backend authorization.
- [x] Case create/read/update and server lifecycle transitions with activity records.
- [x] Evidence upload, server SHA-256, integrity verification and custody history.
- [x] Background processing queue/worker, bounded parsers and persisted source-linked artifacts.
- [x] Timeline, exact-match correlation, graph, analyst-assist, findings, reviewer decisions and report snapshots/exports.
- [x] Server-side case pagination, search, status filter and sorting; React register navigation and loading/error handling.
- [x] Administrator case-member listing, assignment and removal controls.
- [x] Explicit confirmation before connected case closure.
- [x] Playwright coverage for evidence, processing, findings/review/report, assignment, pagination and closure scenarios.

### Current verification state — latest verified head
- [x] Backend pytest: 110 passed; Python syntax compilation passed.
- [x] Frontend TypeScript typecheck and Vite production build passed.
- [x] Documentation and conflict-marker validation passed.
- [x] Playwright: 21/21 browser scenarios passed on commit `5e380c476d7e615eef44a8e14232dfe9d57a81df` (CI run 50114323781).
- [x] Live Flask investigator journey passed: password login, case creation, multipart evidence acquisition, server-side integrity verification and background processing.
- [x] Live Flask reviewer journey passed: case membership assignment, source-linked finding submission, reviewer acceptance, and Markdown, JSON, PDF and DOCX report exports.
- [x] Automated responsive and keyboard acceptance passed, including the skip-to-main-content link and focus transfer.
- [x] Processing-run, artifact, evidence-detail, evidence-verification and custody read paths enforce case membership for non-admin users; regression tests cover denied access and access after assignment.
- [x] Phase 2 parser hardening regression coverage passed, including bounded FFprobe audio/video execution, fail-closed media parser behavior, EXIF/GPS bounds, PDF/DOCX limits, PCAP/PCAPNG and disk metadata validation.

### Remaining human / production sign-offs
- [ ] Manual screen-reader review (NVDA/VoiceOver) and zoom/reflow review recorded by a human. Automated Playwright checks are not a WCAG certification.
- [ ] Independent security and deployment review signed off. The current SQLite/single-worker application is an academic development build, not a production forensic evidence platform.
- [ ] Review parser isolation, operating-system quotas, malware scanning, encryption/key management, immutable or externally anchored evidence storage, backup/restore and monitoring before any real-evidence pilot.
- [ ] Review report authenticity/signing and production evidence-handling requirements.
- [ ] Final team review of PR #4 and explicit merge approval. PR #4 remains draft and unmerged.

Use synthetic training evidence only. Do not represent this branch as production-ready or use it to handle real forensic evidence until the remaining independent human and operational sign-offs are complete.

---

## 1. Final product target

TRACE-DF must support the complete investigation journey:

1. Investigator signs in and opens the workspace.
2. Investigator creates a case and records scope and ownership.
3. Evidence is registered/acquired and linked to the case.
4. The trusted backend calculates an integrity hash and records the initial custody event.
5. Evidence is processed; metadata and supported forensic artifacts are extracted and normalised.
6. Analysis jobs expose real states, progress where measurable, output references, errors, and retry/cancel behaviour where supported.
7. Identified entities and relationships are added to the investigation graph.
8. Events are normalised and presented in a chronological timeline.
9. AI-assisted tasks analyse approved inputs and return structured, traceable outputs.
10. Investigator reviews, accepts, rejects, or annotates suggestions and creates findings.
11. Findings are linked to supporting evidence and included in a report.
12. Case history is retained and the investigator closes the case.

A screen is not a completed feature. The UI, API, domain logic, persistence, permission rules, failure paths, and tests must work together.

## 2. Ownership boundaries

### Vagisha Goyal — frontend, UX, animation, and integration

You own the browser-facing product:

- User journeys, page structure, navigation, visual design system, responsive layouts, and motion system.
- React/TypeScript components, frontend state, forms, client-side validation, file-selection UX, and accessible interactions.
- Case and evidence workspaces, agent console, graph, timeline, findings, reports, audit views, and settings screens.
- Typed API client and integration with Vaidika's documented Flask API endpoints.
- Loading, empty, error, retry, permission-denied, success, and offline states.
- Frontend test coverage, responsive QA, accessibility, and animation performance.

You do not implement backend authentication, trusted evidence storage, server-side hashing, parser execution, database writes, AI model calls, or access-control enforcement. The UI requests these operations through APIs; the server owns them.

### Vaidika Rai — Python / Flask backend

Vaidika owns the server-side system:

- Python/Flask application, configuration, persistence, database schema/migrations, domain models, and service boundaries.
- Authentication, user/role handling, and server-side authorisation.
- Case lifecycle and case membership/ownership.
- Evidence registration, upload handling, secure storage integration, metadata records, trusted hashing, integrity checks, and chain-of-custody events.
- Processing-job orchestration and adapters for selected forensic parsers/tools.
- Artifact normalisation, entity extraction, relationship data, and graph/timeline APIs.
- AI task orchestration, validation of outputs, task logs, and evidence references.
- Findings, report data, audit events, and case closure.
- OpenAPI documentation, backend tests, deployment configuration, and operational logging.

Vaidika does not own the browser UI, React design system, page animations, or frontend interaction testing.

### Shared responsibilities

- Clarify functional requirements and acceptance criteria.
- Agree API contracts before both sides implement the same feature.
- Decide storage, graph, parser, and AI orchestration technology.
- Review security, privacy, and forensic correctness.
- Perform integration tests and final end-to-end acceptance.

---

## 3. Milestone sequence

### Milestone 0 — Requirements freeze and repository baseline

**Both**
- Review the README and this roadmap together.
- Confirm the feature inventory in Section 4.
- Confirm React + TypeScript and Python + Flask (backend source now exists on main).
- Agree the minimum viable evidence types and supported parsing scope.
- Decide which features are MVP and which are stretch goals.
- Create issues for tasks and keep work on feature branches.

**Vagisha**
- Inventory every current frontend page/component.
- Keep the command-centre prototype as a starting point and identify what is demo-only.
- Create a screen-to-feature checklist.

**Vaidika**
- Confirm supported Python version and document Flask/runtime dependency versions; the initial Flask app is already on main.
- Propose domain entities and persistence choices.
- Identify external forensic tools and platform dependencies before committing to them.

**Exit criteria:** approved module list, ownership, stack, initial architecture, and acceptance criteria.

### Milestone 1 — Architecture and API handshake

**Both**
- Review API_CONTRACT_DRAFT.md.
- Agree request/response shapes, IDs, status enums, error format, pagination, and authentication approach.
- Agree how long-running processing jobs report state: polling first; Server-Sent Events or WebSocket only if justified.
- Generate and maintain OpenAPI as the shared source of truth.

**Vagisha**
- Add typed DTOs/API interfaces from the approved contract.
- Build a clearly isolated mock-data adapter for UI work while endpoints are unavailable.
- Never mix fake data into the live API adapter.

**Vaidika**
- Publish initial OpenAPI endpoints and DTOs.
- Add consistent validation and error responses.
- Provide local test credentials and safe synthetic seed data only for development.

**Exit criteria:** frontend can compile against agreed types; backend can run and expose documented health/auth endpoints.

### Milestone 2 — Application foundations

**Vagisha**
- Finish app shell: sidebar, header, route handling, responsive navigation, page transitions.
- Establish tokens for colour, typography, spacing, borders, depth, shadows, focus, and status.
- Create reusable components: buttons, inputs, tables, status chips, dialogs, tabs, empty states, skeletons, alerts, file rows, and data cards.
- Add reduced-motion behaviour and keyboard focus rules.

**Vaidika**
- Harden the Flask structure: blueprints, service boundaries, DTOs, validation, exception handling, configuration profiles, and migration tooling.
- Add authentication and server-side role/permission checks.
- Add health checks and structured application logs without logging evidence contents or secrets.

**Exit criteria:** frontend shell runs; backend boots; API health/auth path is documented and testable.

### Milestone 3 — Authentication and case management

**Vagisha**
- Build sign-in/session-expired/unauthorised states.
- Build case list, search, filters, sorting, pagination, and empty states.
- Build create-case form, case detail workspace, edit flow, activity history, status changes, and close-case confirmation.
- Display actions according to server-provided permissions; do not rely on hidden buttons as security.

**Vaidika**
- Implement user/session endpoints and role-based authorisation.
- Implement case create/read/update/list and lifecycle status transitions.
- Validate fields, ownership, access, and status changes.
- Persist case history/audit events.

**Acceptance:** an authorised user can create a case, retrieve it, update it, see its activity, and close it; unauthorised access is rejected by the backend.

### Milestone 4 — Evidence registration, integrity, and custody

**Vagisha**
- Build evidence registration and file-selection/drop-zone UI.
- Show allowed file types/size limits from the agreed service configuration.
- Show upload progress, cancellation/retry where supported, and clear failures.
- Build evidence list/detail screens with source, type, size, registered-by, timestamps, hash algorithm/value, integrity status, and custody history.
- Keep file bytes out of browser logs and analytics.

**Vaidika**
- Implement secure evidence registration/upload and storage reference handling.
- Validate file size/type and reject unsafe paths or malformed metadata.
- Calculate SHA-256 on the trusted server side at acquisition/registration.
- Persist algorithm, hash, source metadata, file reference, actor, timestamps, and initial custody event.
- Implement integrity re-check as a new result/event; never overwrite the original record.
- Enforce case-level permissions and audit access/handling actions.

**Acceptance:** upload a safe test fixture; backend stores it; returned record includes the server-calculated digest; later re-check records pass/fail and a custody event; UI displays the server result. Do not use real private evidence in test fixtures.

### Milestone 5 — Forensic processing and artifact normalisation

**Vagisha**
- Build processing queue and job-detail screens.
- Display queued/running/completed/failed/cancelled states from real job data.
- Build artifact explorer with filters, previews, metadata, source evidence, and parser provenance.
- Add retry controls only when the backend says retry is allowed.

**Vaidika**
- Define supported file/evidence types and processing limits.
- Implement asynchronous processing jobs and status persistence.
- Integrate selected parsers/tools only after testing installation, licensing, input compatibility, and output handling.
- Normalise extracted artifacts to consistent DTOs.
- Retain parser/tool version, input evidence reference, timestamps, warnings, and output references.
- Handle malformed files, timeouts, partial results, and worker failures.

**Acceptance:** an uploaded test fixture produces a recorded job and expected sample artifacts; failures are visible and do not silently appear as successful analysis.

### Milestone 6 — AI-agent orchestration

**Vagisha**
- Build agent overview, task queue, task detail, execution timeline, input/output viewer, and approval/rejection controls.
- Display each agent's real task state and backend-provided output.
- Clearly distinguish suggestions from verified facts and investigator conclusions.
- Link every proposed finding to source artifact/evidence references.
- Never animate fake progress as if a model is running.

**Vaidika**
- Define agent roles and contracts: input schema, task, context limits, output schema, evidence references, status, error, and provenance.
- Implement orchestration, job state, retries/timeouts, and execution logs.
- Persist relevant model/configuration versions without leaking secrets.
- Validate model output against schemas and mark ungrounded/unsupported claims.
- Store outputs as suggestions requiring investigator review.
- Agree the implementation approach: Python orchestration or a separate internal AI service behind a documented API. Do not add a separate runtime without agreement.

**Acceptance:** one controlled test task can be submitted, tracked, and completed/failed; output is schema-validated and carries source references; UI shows it as a suggestion until reviewed.

### Milestone 7 — Intelligence graph and timeline

**Vagisha**
- Build interactive graph canvas with zoom, pan, node selection, edge inspection, filtering, search, and detail panel.
- Build timeline with range controls, event groups, source links, and selected-event details.
- Provide keyboard-accessible alternatives to graph-only exploration.
- Add loading, no-results, and large-dataset states.

**Vaidika**
- Define entity/event/relationship schemas and provenance.
- Implement relationship extraction and graph query APIs.
- Implement timestamp normalisation, source timezone retention, event ordering, and timeline queries.
- Select graph persistence (for example Neo4j) only after agreeing the data model and deployment cost.
- Preserve source artifact references for every node, edge, and event.

**Acceptance:** graph and timeline are derived from persisted artifacts; selecting a node/event reveals its source; no relationship is presented as a confirmed fact without a recorded basis/status.

### Milestone 8 — Findings, reports, audit, and case closure

**Vagisha**
- Build findings workspace with evidence citations, analyst notes, status, and review controls.
- Build report builder, preview, export status, and version/history screens.
- Build audit trail and case closure checklist/confirmation.
- Ensure exported views distinguish machine suggestions from investigator-approved conclusions.

**Vaidika**
- Implement findings and review state persistence.
- Generate reports from validated case/evidence/findings data.
- Record report versions and export metadata.
- Implement audit history and case closure rules.
- Ensure closed cases retain read-only history according to the project policy.

**Acceptance:** report references the correct case, evidence, findings, and review state; closure/report actions appear in audit history.

### Milestone 9 — Hardening, testing, and demonstration

**Vagisha**
- Responsive testing for desktop/tablet/mobile.
- Keyboard and screen-reader pass; reduced-motion pass.
- Visual regression and end-to-end tests for critical workflows.
- Profile graph rendering, Motion effects, and any 3D scenes before enabling them globally.
- Test offline, expired session, API timeout, malformed response, permission failure, and empty datasets.

**Vaidika**
- Unit and integration tests for services, repositories, controllers, permissions, uploads, hashes, processing jobs, and audit.
- Test malformed/oversized files and parser failures.
- Check secret handling, input validation, authorisation boundaries, and data isolation.
- Provide seeded, synthetic demo data and documented local setup.
- Verify backup/recovery and safe error responses to the extent supported by the project scope.

**Both**
- Run the full agreed test checklist.
- Demonstrate one case from creation through evidence registration, processing, graph/timeline review, finding, report, and closure.
- Fix blockers before tagging a demo/release build.

---

## 4. Master feature checklist — implementation status (17 December 2026)

Status key: **[x]** implemented in the current development branch; **[~]** partially implemented or development-only; **[ ]** not implemented. These statuses describe source-backed scope, not production certification.

### Platform and cases
- [x] Authentication and session handling — password login, expiring bearer tokens, protected identity endpoint, logout/revocation; frontend connected-session support.
- [x] Roles/permissions — admin, investigator and reviewer roles; case-membership checks and role-gated operations.
- [~] Case creation, editing, assignment, status, history, and closure — core API lifecycle, membership administration, activity history and frontend create/edit/status flows exist; complete assignment UX and formal closure checklist remain.
- [~] Search, filters, sorting, and pagination — search/filter/sort UI exists; consistent server-side pagination is not implemented.
- [x] Audit history — persisted case activity, custody history, processing/task/review records and audit views.

### Evidence lifecycle
- [x] Evidence registration and source details.
- [~] Secure upload and storage reference — streamed upload, quarantine, generated storage names, size limit and read-only files; production immutable storage, encryption and full threat review remain.
- [x] Server-side SHA-256 calculation.
- [x] Integrity re-checks and history.
- [x] Chain-of-custody events — hash-linked application ledger; not blockchain, signed evidence or externally anchored timestamps.
- [x] Evidence preview/metadata and artifact links within the supported UI/API scope.
- [x] Derived artifact vs original evidence distinction — original evidence remains separately stored; processing artifacts reference evidence and run identifiers.

### Forensic processing
- [x] Processing jobs and persisted queued/running/completed/failed states with a separate worker and interrupted-job recovery.
- [x] Metadata extraction for documented supported formats.
- [~] Artifact parsing/normalisation — bounded text/JSON/XML/CSV, classic PCAP/PCAPNG metadata, partition/superblock, ZIP directory and SQLite schema metadata; specialist parsing remains limited.
- [x] Parser provenance/version and warnings/limitations recorded on processing runs.
- [~] Error/timeout/partial-result handling — failures and unsupported content are represented; isolated parser sandbox, hard execution timeouts and cancellation/retry policy remain.

### Intelligence
- [x] Agent definitions and task contracts for deterministic read-only analyst-assist workflows.
- [x] Agent execution status, inputs, outputs, errors, persistence and source traceability.
- [~] Investigator review of AI suggestions — human review is mandatory and finding review exists; full agent-output approval/annotation workflow and autonomous orchestration are not implemented.
- [~] Entity identification — supported indicators and bounded protocol metadata, not broad semantic entity resolution.
- [~] Relationship graph and provenance — exact cross-evidence indicator relationships with source links; no semantic graph database.
- [x] Timeline reconstruction and exact-match event/indicator correlation within parser limits.
- [x] Findings linked to evidence and review decisions persisted.

### Reporting and operations
- [x] Report composition/preview/export — persisted report snapshots and Markdown/JSON/PDF/DOCX exports.
- [x] Report version/history — persisted snapshots with version metadata.
- [~] Case closure workflow — backend status transitions and read-only closed/archived restrictions; formal checklist/sign-off UX remains.
- [~] Administration/preferences — role and user provisioning CLI plus frontend preferences; no complete admin console or institutional account lifecycle.
- [~] Security, audit, accessibility, responsiveness, and performance — meaningful baseline and automated checks exist; production threat model, parser isolation, encryption/key management, backup/restore, formal accessibility and load testing remain.

**Do not mark the project production-ready.** The supported academic workflow is substantially implemented, but the remaining [~] items are explicit scope boundaries and release gates, not invisible TODOs. Use synthetic training evidence only.

---

## 5. API handshake — how to avoid integration confusion

1. Agree the endpoint and DTO in API_CONTRACT_DRAFT.md before building a feature.
2. Vaidika owns the server implementation and updates the OpenAPI specification.
3. Vagisha owns the typed frontend client and maps UI state to the agreed DTO.
4. Both use the same synthetic fixture/example response.
5. Breaking changes require a contract update and a coordinated frontend/backend change.
6. Never let the frontend invent a field or status that the backend does not return.

Suggested processing states: QUEUED, RUNNING, COMPLETED, FAILED, CANCELLED. Final values must be agreed and documented.

---

## 6. Branching and review workflow

For the exact clone, branch, push, pull-request, update and conflict-resolution commands, follow [TEAM_GIT_WORKFLOW.md](TEAM_GIT_WORKFLOW.md). Vaidika's initial Python/Flask backend is already on `main`; Vagisha's frontend branch now needs to merge that backend commit before PR #1 can be treated as an integrated application. Backend code currently lives at the repository root, not under `backend/`.

- main stays the stable integration branch.
- Vagisha continues on `feature/trace-df-frontend-foundation` while PR #1 is under review; later frontend slices can use `feature/frontend-*` branches.
- Vaidika uses `feature/backend-*` branches and owns the current root-level Python backend files (`__init__.py`, `auth.py`, `cases.py`, `custody.py`, `db.py`, `evidence.py`, `forensic.py`, `processing.py`, `analysis.py`, `util.py`).
- Keep PRs focused and target `main`; merge frontend and backend independently when the changes do not depend on unmerged shared files.
- Coordinate edits to shared API/docs/workflow files to avoid simultaneous conflicting changes.
- Each feature is submitted as a pull request with tests and screenshots/logs where appropriate.
- Merge only after relevant checks pass and the other teammate has reviewed the API/UI impact.
- Do not push unfinished work directly to main.
- Never commit secrets, real forensic evidence, API keys, personal data, or private case files.

## 7. Definition of done for each feature

- [ ] Requirement and acceptance criteria are written.
- [ ] Frontend and backend ownership are clear.
- [ ] API contract is agreed and documented.
- [ ] Positive path works.
- [ ] Validation, permissions, empty, loading, failure, and retry states are handled.
- [ ] Unit/integration/UI tests pass.
- [ ] Evidence/provenance and audit requirements are satisfied where relevant.
- [ ] Responsive and accessibility behaviour is checked.
- [ ] README/docs are updated if setup or behaviour changed.
- [ ] Pull request reviewed and CI passed.

## 8. TRACE-DF release acceptance — 17 December 2026

This section supersedes the earlier historical task lists above. The current implementation is the Python/Flask backend and React/TypeScript frontend on `work/trace-df-auth-and-ux`; do not restart the obsolete Java/Spring Boot setup or old frontend-only plan.

### Implemented and covered by repository tests

- Authenticated investigator/reviewer/admin workflows, expiring and revocable bearer tokens, password login, case membership and scoped case/evidence/processing access.
- Evidence upload to quarantine, acquisition SHA-256, re-verification, hash-linked custody events, failure cleanup and membership checks.
- Persisted processing runs/jobs, worker restart recovery, supported bounded parsers and source-linked artifacts.
- Case-scoped timeline, graph, exact-match correlation and curated historical intelligence with explicit human linking.
- Persisted analyst-assist tasks and optional constrained LLM synthesis; outputs remain suggestions and require human review.
- Finding drafts, source/artifact validation, reviewer decisions, revision workflow, versioned report snapshots and Markdown/JSON/PDF/DOCX backend exports.
- React workspace connected to the Flask API, case/evidence workflows, processing, agent tasks, findings and report workflows.
- GitHub Actions pipeline for backend pytest, Python compile checks, frontend typecheck/build, Playwright and documentation validation.

### Current acceptance gates

- [ ] Latest HEAD `11612c3fe0656a05b8a3b3f8f7766ebdf3f65973`: wait for GitHub Actions to finish and record all job conclusions. Earlier CI runs passed backend and docs, but one frontend run failed on a TypeScript `unknown` render expression; that expression was corrected and typecheck subsequently passed. The complete E2E result is not yet confirmed.
- [ ] Confirm Playwright tests against the latest HEAD, including the new mobile navigation focus-return and Escape-dismissal assertions and the JSON/PDF/DOCX export controls.
- [ ] Perform manual keyboard/focus-order and screen-reader review on supported browsers. Automated viewport and keyboard tests are not a substitute.
- [ ] Verify report downloads for Markdown, JSON, PDF and DOCX against a live Flask test server, not only mocked browser responses.
- [ ] Complete independent security review: authentication throttling, secrets, CORS/origin policy, upload limits, quarantine permissions, path handling, audit integrity, SQLite concurrency and dependency/image pinning.
- [ ] Complete deployment rehearsal with persistent volumes, worker restart, backup/restore, migration and rollback. Current Compose setup is a single-node academic development deployment, not a hardened production environment.
- [ ] Team review and approval of the complete PR diff before merge.

### Branch reconciliation

The feature branch now has the current `main` HEAD as its merge base (zero commits behind). The two main-branch commits are therefore incorporated in the ancestry; no force-push or destructive ref update is required. Keep PR #4 in draft until every acceptance gate above is evidenced and the team has reviewed the changes.

### Operational and forensic limitations — do not represent as production-ready

- Use synthetic training evidence only. No production evidence handling until parser isolation, encryption/key management, immutable or externally anchored storage, access/security review, monitoring and disaster recovery are implemented and independently validated.
- Filesystem support is limited to bounded partition and filesystem metadata; there is no directory traversal or file recovery. Memory analysis (Volatility 3), EWF, packet reassembly, TCP stream reconstruction and general payload decoding remain unsupported.
- The optional LLM integration is constrained synthesis, not autonomous agent orchestration. Exact source references and human review are required.
- Report exports are unsigned drafts; they do not certify findings, establish authenticity or guarantee admissibility.
- SQLite and the current single-worker queue are not a distributed production job system. Production deployment requires a migration/concurrency strategy and operational controls.

### Release completion checklist

- [x] Latest CI green on commit `decb2ac1d6093a7d7dc1dece04ed0521e7c160e8`: backend pytest (102 passed), Python compile, TypeScript, production build, documentation checks and all 18 Playwright browser scenarios passed. This is the verified CI baseline before subsequent Phase 2 parser and accessibility changes; the latest branch HEAD must pass again before acceptance.
- [x] Live integrated synthetic acceptance: Playwright started the real Flask API and worker and exercised investigator password login, case creation, multipart evidence upload, server-side integrity verification and background processing with provenance.
- [ ] Reviewer-role integrated acceptance and all report export formats against a live Flask service.
- [ ] Manual screen-reader review recorded by a human (NVDA/VoiceOver); automated accessibility checks do not certify WCAG conformance.
- [ ] Independent security and deployment review signed off; the current app remains development-only and synthetic-evidence-only.
- [ ] PR diff reviewed by both project members.
- [ ] Merge only after the above gates are satisfied and explicitly approved.


## 9. Phase 4 checkpoint — UI/UX, security and final acceptance (18 December 2026)

### Automated work included in the Phase 4 implementation

- [x] Responsive browser checks cover mobile, tablet and desktop widths, including horizontal-overflow assertions and reduced-motion mode.
- [x] Mobile navigation supports keyboard opening, Escape dismissal and focus restoration; skip-to-main and visible focus styling are present.
- [x] Evidence acquisition dialog focus management: initial focus, Tab/Shift+Tab containment, Escape dismissal when no upload is active, and focus restoration to its opener. Playwright regression coverage added.
- [x] Live Flask reviewer acceptance covers denial before membership, explicit reviewer assignment, source-linked finding submission, reviewer decision, and four report export endpoints.
- [x] Export assertions validate attachment filenames, nosniff, media types, payloads, Markdown evidence references, JSON identity, PDF signature and DOCX ZIP signature.
- [ ] Manual NVDA/VoiceOver screen-reader review, zoom/reflow and contrast review by a human.
- [ ] Independent security review and deployment rehearsal (persistent volumes, worker restart, backup/restore, migrations and rollback).
- [ ] Both project members' review and explicit approval of PR #4. Keep it draft and unmerged until approval.

### Phase 4 boundary

This closes academic-demo hardening that can be verified in source and CI; it does not provide production-grade immutable evidence storage, key management, distributed workers, parser sandboxing or formal security certification. Continue synthetic training evidence only. Filesystem recovery, Volatility 3 memory analysis, EWF processing, TCP stream reconstruction/payload reassembly and autonomous multi-agent orchestration remain unsupported.


## 10. Consolidated Phase 1–4 implementation status — 22 December 2026

This is the current phase tracker and supersedes older phase status notes above where they conflict. Status is based on the current integrated branch source and latest successful CI, not on the date of an earlier checklist.

| Phase | Scope | Implementation status | Evidence / remaining boundary |
|---|---|---|---|
| 1 — Foundation and access | React/Flask integration, authentication, roles, case membership, core case workflows and API foundation | **Implemented for the academic development scope** | Backend and live Flask browser acceptance pass; production identity lifecycle, independent security review and deployment hardening remain release gates. |
| 2 — Evidence and processing | Upload, server digest/re-verification, custody chain, bounded parsers, persisted processing queue/worker and provenance | **Implemented for supported formats and academic scope** | Backend parser/security regression tests and live investigator vertical slice pass; sandboxing, hard OS quotas, encryption, immutable storage and excluded specialist formats remain unsupported. |
| 3 — Investigation intelligence and review | Timeline, exact-match correlation/graph, historical context, analyst-assist, findings, reviewer decisions and reports | **Implemented for the documented bounded workflow** | Backend and live reviewer/export acceptance plus browser E2E pass; no semantic GraphRAG, attribution inference or autonomous forensic decisions. |
| 4 — UI/UX, security baseline and acceptance | Responsive connected UI, accessibility foundations, keyboard navigation/dialog handling, export verification, CI and documentation | **Automated academic-demo implementation complete; human sign-off pending** | Latest CI passes; manual NVDA/VoiceOver, zoom/reflow/contrast, independent security review, operational deployment rehearsal and team review remain outstanding. |

### Latest integrated verification

- Branch: `work/trace-df-auth-and-ux`
- Verified CI commit: `77b1f3af1bbafd04313eec6c0334ce9ea2ee9d08`
- GitHub Actions run: [50487945019](https://github.com/vagiiii/minor/actions/runs/50487945019)
- Backend pytest: **113 passed**, one warning; Python syntax check passed.
- Frontend TypeScript typecheck and production build: passed.
- Playwright: **23 scenarios passed**, including real Flask investigator and reviewer acceptance.
- Repository documentation validation: passed.

The latest CI run predates the documentation-only reconciliation commits that update this tracker, the backend audit and API contract. Those documentation commits must receive a fresh CI run before the current HEAD is described as fully green.

### Remaining release sign-offs — not silently marked complete

1. Human screen-reader review using NVDA/VoiceOver; verify announcements, landmarks, focus order and error/status messaging.
2. Human zoom/reflow and contrast review across key application states and supported viewports.
3. Independent security review covering authentication, authorization, upload/quarantine, parser execution, secrets, CORS, dependency/container pinning and audit integrity.
4. Deployment rehearsal for persistent storage, worker restart/recovery, database migration/rollback, backup/restore, monitoring and incident recovery.
5. Review the complete PR #4 diff with both project members and obtain explicit approval before merging.

Until these sign-offs are recorded, TRACE-DF remains an academic development build. Continue synthetic training evidence only; do not claim production readiness, evidence admissibility or digitally signed report authenticity. PR #4 remains draft and unmerged; `main` remains untouched.
