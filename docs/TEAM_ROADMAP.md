# TRACE-DF — Two-Person Team Roadmap

**Frontend owner:** Vagisha Goyal  
**Backend owner:** Vaidika Rai  
**Stack:** React + TypeScript frontend; Python + Flask backend; SQLite

This roadmap divides the work so both people can develop in parallel without duplicating responsibilities or guessing each other's interfaces. It is a delivery checklist, not a calendar estimate. Complete and verify each milestone before treating its dependent integration as finished.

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

## 4. Master feature checklist — do not drop these

### Platform and cases
- [ ] Authentication and session handling
- [ ] Roles/permissions
- [ ] Case creation, editing, assignment, status, history, and closure
- [ ] Search, filters, sorting, and pagination
- [ ] Audit history

### Evidence lifecycle
- [ ] Evidence registration and source details
- [ ] Secure upload and storage reference
- [ ] Server-side SHA-256 calculation
- [ ] Integrity re-checks and history
- [ ] Chain-of-custody events
- [ ] Evidence preview/metadata and artifact links
- [ ] Derived artifact vs original evidence distinction

### Forensic processing
- [ ] Processing jobs and real statuses
- [ ] Metadata extraction
- [ ] Artifact parsing/normalisation
- [ ] Parser provenance/version and warnings
- [ ] Error/timeout/partial-result handling

### Intelligence
- [ ] Agent definitions and task contracts
- [ ] Agent execution status, inputs, outputs, errors, and traceability
- [ ] Investigator review of AI suggestions
- [ ] Entity identification
- [ ] Relationship graph and provenance
- [ ] Timeline reconstruction and event correlation
- [ ] Findings linked to evidence

### Reporting and operations
- [ ] Report composition/preview/export
- [ ] Report version/history
- [ ] Case closure workflow
- [ ] Administration/preferences
- [ ] Security, audit, accessibility, responsiveness, and performance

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

## 8. Immediate next actions

### Vagisha — frontend work remaining

The current React branch includes an investigator dashboard, multi-case log, case-specific workspace routes, case edit/status controls, a sample graph explorer and metadata-only evidence intake. Flask backend endpoints now also exist on `main`, but the frontend is not connected to them yet. Focus next on:

1. Run the frontend locally and complete desktop/mobile visual and interaction QA.
2. Harden URL routing with authentication guards, route-level error handling and deep-link tests; URL paths, browser history and a not-found view are already implemented.
3. Refactor the workspace page into feature modules and reusable design-system components.
4. Complete case forms, edit/status/close UI, validation, pagination and all loading/empty/error states.
5. Replace metadata-only browser drafts with the Flask multipart upload, backend hash verification, evidence detail and custody history; add upload progress/failure/retry states and align the endpoint contract.
6. Connect graph and timeline to Flask analysis endpoints; add pan/drag, fit-to-view, keyboard-accessible relationship list, source links and richer timeline filters.
7. Complete AI task detail/review, findings editor/history, report composer/export UX, and audit filters.
8. Add unit/component/E2E tests and browser-based accessibility checks.
9. Integrate one vertical slice at a time from an OpenAPI specification generated from the actual Flask routes.

See [FRONTEND_IMPLEMENTATION_PLAN.md](FRONTEND_IMPLEMENTATION_PLAN.md) for the frontend-only sequence and implementation notes.

### Vaidika — backend work

1. Confirm Java and Spring Boot versions and create the backend project.
2. Propose the initial domain model for users, cases, evidence, custody events and processing jobs.
3. Publish the first OpenAPI contract for authentication, cases and evidence.
4. Implement and test those endpoints before expanding into parsers, agents, graph and reports.

### Shared first checkpoint

Both teammates sign off on the initial case and evidence API contract before the first end-to-end integration.
