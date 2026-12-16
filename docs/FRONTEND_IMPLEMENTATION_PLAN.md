# TRACE-DF Frontend Implementation Plan — Vagisha

**Owner:** Vagisha Goyal  
**Stack:** React, TypeScript, Vite, Motion for React, Lucide  
**Backend partner:** Vaidika Rai — Python/Flask  
**Design direction:** editorial forensic console with warm mineral colours, restrained cinematic motion, and reduced-motion accessibility.

> **Status update — 17 December 2026.** This section is the current source of truth. Older baseline statements below are historical and must not be used as today's status.

## Current implemented state

- **Investigator access:** connected bearer-token session, protected routes, server-verified identity and role, logout, expiry and revocation support. Demo mode remains clearly separate.
- **Case management:** live case list/create/read/update/status, membership-based access, case activity and manifests. Server-side pagination/search/status filtering/sorting, previous/next navigation, administrator member listing/assignment/removal, status refresh and explicit closure confirmation are implemented on the integration branch; latest browser verification is pending.
- **Evidence:** connected multipart upload, server-calculated SHA-256, integrity re-check, evidence metadata and custody history. The backend acquisition path now rolls back failed writes and removes temporary files.
- **Processing:** persisted background job queue and separate worker; queued/running/completed/failed states, integrity-gated processing, parser limitations and provenance.
- **Analysis:** API-backed timeline, exact indicator correlation and evidence/indicator graph; graph remains deterministic and limited to extracted indicators, not semantic entity resolution.
- **Analyst assist:** deterministic read-only workflows with persisted task history; optional constrained LLM synthesis requires explicit HTTPS provider configuration and human review.
- **Findings/reports:** source-linked finding drafts, reviewer decisions, persisted report snapshots and Markdown/JSON/PDF/DOCX export endpoints.
- **Motion/accessibility:** responsive React workspace, route transitions and reduced-motion support; automated browser tests are part of CI.

## Remaining frontend work

1. Complete visual QA at desktop/tablet/mobile breakpoints and keyboard/screen-reader review.
2. Verify the latest pagination, assignment/removal and case-closure browser tests on a fresh green CI run.
3. Finish agent-output review/annotation UX and ensure suggested content remains distinct from approved findings.
4. Complete case closure checklist/sign-off and report version/history presentation.
5. Add connected graph/timeline/findings/report E2E coverage and large-result handling.
6. Add a formal accessibility audit and performance/load checks against large synthetic datasets.
7. Keep deployment and all live-evidence use blocked until the backend security and operations gates are reviewed.


## Existing detailed roadmap (historical planning)

# TRACE-DF Frontend Implementation Plan — Vagisha

**Owner:** Vagisha Goyal  
**Stack:** React, TypeScript, Vite, Motion for React, Lucide  
**Backend partner:** Vaidika Rai — Python/Flask / Flask  
**Design direction:** experimental futuristic, high-impact cinematic motion, applied consistently across the complete application.

For overall two-person sequencing, see [TEAM_ROADMAP.md](TEAM_ROADMAP.md). For endpoint shapes, see [API_CONTRACT_DRAFT.md](API_CONTRACT_DRAFT.md).

## 1. Current frontend baseline — verified against the code

The repository currently contains a React + TypeScript + Vite single-page application with a dedicated investigator dashboard, cases register, lightweight URL routing and case-scoped workspace routes. The routes and demo records are client-side only; there is no Python/Flask API connection.

### Implemented prototype foundation

| Area | What is present | Current limitation |
|---|---|---|
| App shell | Sidebar, top bar, responsive mobile navigation, lightweight URL paths, browser back/forward and explicit not-found page | No authentication guards or Python/Flask API connection |
| Investigator Dashboard | Assigned-case summary, review queue, work shortcuts and calculated demo metrics | Synthetic/local browser data; no live alerts, identity, tasks or server metrics |
| Cases Log | Multi-case register, search, status filter, sorting, create/edit, assignment and status change with closure confirmation | Demo cases stored in this browser sessionStorage only; no server persistence, pagination or real permissions |
| Global Evidence Lab | Synthetic inventory, search/selection, metadata display and local file selection | No upload, processing, trusted integrity verification, custody history or parser |
| AI Operations | Four proposed agent-role cards | No task submission, model execution, output, polling or approval |
| Global Intelligence Graph | Six sample nodes, sample edges, selectable node and inspector | Not connected to a graph API; advanced graph navigation remains incomplete |
| Timeline | Sample events and category filter | No range controls, timezone normalisation or real source events |
| Findings | Static draft findings with list/detail selection | No create/edit or review decisions |
| Reports | Sample register and static outline preview | No report generation, export or history |
| Audit Trail | Static sample entries | Not an authoritative server audit log |
| Case Workspaces | Dedicated routes for Overview, Evidence, Forensic Analysis, Graph, Timeline, AI, Findings, Reports, Custody and Case Audit | Case-specific sample fixtures only; backend operations are not connected |\n| Case Graph explorer | Sample graph search, type filters, zoom controls, node selection and inspector | Only a six-node fixture; no real layout engine, pan/drag, provenance API or graph persistence |\n| Evidence metadata intake | Case-specific metadata draft, optional training-file name/size, saved and expandable local draft metadata | LocalStorage only; no upload, trusted hash, secure storage or authoritative custody record |\n| Settings | App-wide motion and compact-density controls | Settings last only in React memory and are lost on refresh |
| Help | Static guidance about prototype behaviour | No dynamic help content |

### Cross-cutting implementation

- Strict TypeScript, React, Vite, Motion for React and Lucide icons.
- Responsive CSS breakpoints and reduced-motion support.
- Motion preference affects app transitions and the overview relationship graph.
- Compact density affects cards, metrics and several lists/tables.
- Keyboard-accessible case selector, create-case dialog focus handling, Escape dismissal, Tab focus loop and labelled file picker.
- Synthetic SHA-256 placeholders are 64 hexadecimal characters, but they are not real digests or verification results.
- GitHub Actions checks dependency installation, TypeScript, production build and basic documentation/conflict markers.

### Not implemented as production workflows

- Authentication route guards and a dedicated not-found route.
- Authentication, session renewal, roles and permission enforcement.
- Typed API client, generated DTOs, request/error handling and live service integration.
- Persistent server-side case CRUD, case history, activity and permission enforcement.
- Evidence upload, progress/retry/cancel, trusted server hashing, integrity checks and chain-of-custody events.
- Processing jobs, parser adapters, artifact explorer and provenance.
- Agent execution, task history, structured outputs and investigator review.
- Persistent graph data, pan/drag/fit-to-view and real timeline reconstruction.
- Finding creation/review, report generation/export and server audit history.
- Browser-based E2E, visual-regression, screen-reader and automated accessibility tests.

All names, counts, timestamps, hashes, findings, events, reports and graph relationships are synthetic fixtures. Never upload private or real forensic evidence to this prototype.
## 2. Frontend outcomes

Vagisha's frontend deliverable is a complete, responsive, accessible investigator-facing application that can:
1. Guide the investigator through the full case lifecycle.
2. Present evidence registration and processing clearly.
3. Show trustworthy server-returned integrity/custody data.
4. Present forensic artifacts with provenance.
5. Visualise AI-agent tasks without pretending they ran.
6. Allow exploration of evidence/entity/event relationships.
7. Present timeline reconstruction and correlations.
8. Support findings review and report preparation.
9. Expose audit history and permissions-aware administration.
10. Integrate with Vaidika's documented Python/Flask APIs.

## 3. Screen inventory and proposed future routes

The paths below are proposals for the router task. They are not active URLs yet; current navigation is held in React state.

| Screen | Proposed route | Primary UI responsibilities |
|---|---|---|
| Authentication | `/login` | Sign-in, session expiry, access errors |
| Command centre | `/workspace` | Case overview, activity, actual service/processing states |
| Case list | `/cases` | Search, filter, sort, paginate, create |
| Case workspace | `/cases/:caseId` | Summary, members, status, activity, evidence, linked analysis |
| Evidence lab | `/cases/:caseId/evidence` | Register/upload, evidence list, metadata, hash and custody records |
| Artifact explorer | `/evidence/:evidenceId/artifacts` | Extracted artifact list/detail, parser provenance, filtering |
| AI operations | `/cases/:caseId/agents` | Tasks, execution states, input/output trace, investigator review |
| Intelligence graph | `/cases/:caseId/graph` | Pan/zoom, nodes/edges, filtering, search, source details |
| Timeline | `/cases/:caseId/timeline` | Chronology, ranges, event sources, correlations |
| Findings | `/cases/:caseId/findings` | Create/review findings, rationale, evidence references |
| Reports | `/cases/:caseId/reports` | Compose, preview, export status, version history |
| Audit history | `/cases/:caseId/audit` | Filterable case/evidence activity records |
| Administration | `/settings` | User preferences and authorised system settings |

## 4. Work packages owned by Vagisha

### FE-01 — Product shell and design system
- Finalise navigation, page layout, breadcrumbs, workspace header, responsive sidebar.
- Define design tokens for colour, typography, spacing, radius, depth, shadows, focus, and status.
- Implement reusable buttons, fields, selects, tabs, tables, dialog/drawer, toasts, status chips, skeletons, empty/error states.
- Create motion tokens and reusable transition variants.
- Add consistent icon sizing and accessible labels.

**Acceptance:** every current view has a consistent shell, responsive behaviour, keyboard focus and documented visual tokens. After routing is added, direct URLs, refresh, browser history, unknown routes and route-level errors must also work.

### FE-02 — Cinematic motion foundation
- Use Motion for React as the default animation layer.
- Keep Motion for React as the current animation dependency. Add GSAP, React Three Fiber or Rive only when a specific interaction needs them; they are not dependencies in the current package.
- Implement reduced-motion variants and a preference control.
- Avoid expensive infinite animation in evidence tables, long lists, and graph nodes.
- Pause/reduce decorative effects when off-screen or when performance is constrained.

**Acceptance:** transitions are consistent, do not block tasks, respect `prefers-reduced-motion`, and do not misrepresent backend activity.

### FE-03 — Authentication and access states
- Sign-in form and validation.
- Loading, invalid credentials, service unavailable, session expired, unauthorised, and forbidden states.
- User/role-aware navigation and actions.
- Protect routes in the UI while relying on backend authorisation as the security boundary.

### FE-04 — Case management
- Case list, search, filters, sorting, pagination.
- Create and edit case forms.
- Case summary and detail tabs.
- Assign/ownership and status presentation.
- Case activity history and close-case confirmation.
- Display permission and validation responses.

### FE-05 — Evidence laboratory
- Drag/drop and file picker UI.
- Pre-upload type/size validation for user feedback; backend remains authoritative.
- Upload progress and cancel/retry if API supports it.
- Evidence source/description form.
- Evidence detail with original/derived distinction.
- Hash algorithm/value and integrity re-check result from server.
- Chain-of-custody history with actor/action/time.
- Metadata preview and linked artifacts.
- Safe file preview behaviour; do not render arbitrary active content.

**Forensic rule:** do not compute or display a browser-only hash as though it were the trusted registered evidence hash. Display the digest returned by Vaidika's trusted backend.

### FE-06 — Forensic artifact explorer
- Display parser-produced artifacts and metadata.
- Filter/group by artifact type, source, date, and status.
- Show parser/tool version, source evidence, extraction time, warnings, and derived-artifact references.
- Handle partial results, parser errors, and unsupported types.

### FE-07 — AI operations
- Agent/task overview and detail.
- Actual backend task state and progress events.
- Input summary and output schema viewer.
- Provenance/evidence references and execution history.
- Error, timeout, retry, cancellation, and approval/rejection states where supported.
- Visually distinguish model suggestions from verified facts and investigator conclusions.

### FE-08 — Intelligence graph
- Graph canvas with pan, zoom, fit-to-view, search, filters, node selection, and edge inspection.
- Side panel containing selected entity/relationship details and source references.
- Cluster/relationship legend and node types.
- Loading, no-graph, no-results, and large-graph behaviours.
- Keyboard-accessible list/table alternative.

### FE-09 — Timeline
- Chronological event list and visual track.
- Time range, event type, source, and entity filters.
- Details on event selection.
- Source artifact links and timezone display.
- Collision/uncertainty presentation where timestamps are incomplete or conflicting.

### FE-10 — Findings, reports, and audit
- Findings list/detail/editor.
- Source-backed rationale and reviewer decision.
- Report composition and preview.
- Export progress/result and version history.
- Audit event filters and event details.
- Case closure checklist and confirmation.

### FE-11 — API integration
- Keep API calls in a typed service layer, not scattered through page components.
- Use the agreed DTOs/OpenAPI shapes.
- Centralise auth/session handling, error mapping, request cancellation, and pagination.
- Use server-returned states as the source of truth.
- Keep demo/mock data adapter separate from the live API client.
- Support polling or event-stream updates according to Vaidika's implemented API.

### FE-12 — Frontend verification
- Typecheck and production build.
- Unit tests for helpers/state transformations.
- Component tests for forms, status rendering, and error paths.
- End-to-end case workflow tests.
- Responsive checks for desktop/tablet/mobile.
- Keyboard navigation and reduced-motion checks.
- Visual regression and interaction checks.
- Performance profile the graph, transitions, and 3D effects.

## 5. Frontend component structure

Adapt folders to the existing app rather than moving files unnecessarily.

~~~text
frontend/src/
├── app/
│   ├── router/
│   ├── providers/
│   └── layouts/
├── design-system/
│   ├── tokens/
│   ├── components/
│   └── motion/
├── features/
│   ├── auth/
│   ├── dashboard/
│   ├── cases/
│   ├── evidence/
│   ├── artifacts/
│   ├── agents/
│   ├── graph/
│   ├── timeline/
│   ├── findings/
│   ├── reports/
│   └── audit/
├── services/
│   ├── api/
│   ├── auth/
│   └── events/
├── shared/
└── tests/
~~~

## 6. Integration rules with Vaidika

- Agree API behaviour and DTOs before connecting a feature.
- Ask for OpenAPI changes instead of guessing endpoint fields.
- Do not make fake API responses indistinguishable from live responses.
- Every long-running operation must display a backend job state, not a locally invented percentage.
- File-upload UX must follow server size/type limits and errors.
- Hide or disable UI actions according to permissions, but never treat frontend hiding as access control.
- Keep evidence details copyable and readable; avoid effects that obscure them.

## 7. Definition of done for a frontend feature

- [ ] User flow and acceptance criteria reviewed.
- [ ] Responsive layout implemented.
- [ ] All states implemented: loading, empty, validation, success, error, forbidden.
- [ ] Keyboard/focus and reduced-motion behaviour checked.
- [ ] Real API integration or explicitly labelled mock adapter.
- [ ] No invented backend field or fake processing state.
- [ ] Unit/component/e2e coverage appropriate to the feature.
- [ ] Typecheck and production build pass.
- [ ] PR reviewed and CI green.

## 8. Remaining frontend work — Vagisha only

The investigator dashboard, multi-case register and case-scoped workspace routes are now added as client-side demo foundations. Do not treat them as a completed product. Your remaining work is to make the workflows complete, integrate the API and finish visual QA. Some integration tasks depend on agreed APIs, but frontend preparation and UI work can proceed independently.

### Priority A — Start immediately

1. **Run and inspect the application locally.** Open every sidebar item, create a temporary demo case, search/filter cases and evidence, select graph nodes, filter timeline events, inspect findings/reports and toggle settings. Test desktop and mobile widths.
2. **Add real URL routing.** Add routes for Overview, Investigations, Evidence Lab, Intelligence Graph, Timeline, AI Operations, Findings, Reports, Audit Trail, Settings and Help. Support direct links, refresh, browser back/forward and a not-found route.
3. **Refactor the page module.** Move each module into feature folders. Extract buttons, fields, tables, dialogs, notices, status tags, loading/empty/error states and layouts into reusable components. Add shared TypeScript domain types.
4. **Complete case interactions.** Add pagination, bulk/advanced filtering if required, richer case activity/history and loading/empty/error states. Current create/edit/assignment/status/closure actions only change browser-local demo records.
5. **Complete evidence UI.** The case-scoped metadata-only draft form is present. Next add a backend-ready upload adapter, accepted type/size guidance, progress/success/failure/cancel/retry states, evidence detail and custody-history views. Do not calculate a browser hash and label it forensic verification.

### Priority B — Complete module experiences

6. **Intelligence Graph:** sample graph search, type filters, zoom and node inspector are present. Add pan/drag, fit-to-view, edge filters, relationship list/table and real backend provenance.
7. **Timeline:** add date/time range, source/entity filters, selected-event details, timezone display and treatment of ambiguous/conflicting timestamps.
8. **AI Operations:** add task detail with inputs, outputs, schema, warnings, sources, status history and review controls. Keep task actions disabled until real endpoints exist.
9. **Findings and reports:** add finding editor, rationale/source links, reviewer state/history, report composer, preview and export-state UX. Never display export success without a service response.
10. **Audit and administration:** add actor/action/date filters and detail views. Keep the audit view labelled as demo until authoritative server events exist.

### Priority C — Quality and integration

11. **Accessibility:** verify keyboard-only use, focus visibility/return, screen-reader labels, contrast, 200% zoom and reduced motion. The current improvements are a starting point, not a completed WCAG audit.
12. **Testing:** add unit/component tests and browser E2E tests for the case-to-report journey. Cover validation errors, empty results, failed requests, expired sessions and forbidden actions.
13. **Typed API layer:** build an API client, shared DTOs, central error handling, cancellation, pagination and session handling from the agreed OpenAPI contract.
14. **Integrate one vertical slice at a time:** begin with read/create case, then evidence registration/upload and server digest, then processing jobs, graph/timeline, AI, findings, reports and audit.
15. **Release checks:** responsive visual QA, graph performance checks, type-check, production build, automated tests and PR review.

### Local working routine

Run these commands from the repository:

    cd frontend
    npm install
    npm run typecheck
    npm run build
    npm run dev

**Frontend definition of done:** every required view and interaction works, real services are used where available, demo states remain clearly labelled, loading/empty/error/forbidden states exist, accessibility and responsive checks pass, and automated checks are green.

## Connected-mode implementation update — 16 December 2026

The React application now has explicit connected-mode implementations for persisted findings, reports, the forensic processing panel, the backend intelligence graph, and the parser-derived timeline. Demo mode retains its clearly labelled synthetic examples. The connected views must never fall back to demo fixtures after an API error.

### Connected frontend acceptance checklist

- [x] Findings list and creation use the authenticated case findings API; each new finding requires a case-owned evidence source and rationale.
- [x] Draft findings can be submitted; submitted findings expose reviewer accept/reject actions backed by the reviewer/admin endpoint.
- [x] Report snapshots are generated from persisted case/evidence/accepted-finding records and can be exported as JSON.
- [x] Intelligence graph view reads backend evidence/indicator nodes and exact-match edges; labels the limited relationship semantics.
- [x] Timeline view reads parser-derived events and displays timestamp, evidence ID, source file, line, run and digest.
- [x] Forensic processing view lists runs, starts supported profiles and displays source-linked artifacts and limitations.
- [x] Connected graph and parsed timeline E2E acceptance tests added (latest CI pending).\n- [ ] Add end-to-end coverage for finding create/submit/review and report generation/export.
- [ ] Add user-visible pagination/large-result handling for large findings, reports and graph/timeline responses when backend pagination is available.
- [ ] Complete responsive browser QA at desktop/tablet/mobile widths and keyboard/screen-reader review for the connected views.
- [x] Backend identity endpoint and authenticated session profile are connected.\n- [ ] Replace/secure production credential provisioning, token refresh/rotation and session persistence before deployment.

### Important limitations

The current backend has no AI task execution API, no authentication/login/refresh/revocation or `/me` endpoint, and no assignment/permissions payload for case-specific access. AI agent screens therefore remain task-specification previews and must not claim that an agent executed. Reports currently return JSON snapshots, not signed PDF/official reports. Graph edges are exact indicator matches and are not proof of attribution. The parsed timeline is limited to the formats actually supported by the deterministic processor.


## Connected graph and timeline implementation — 17 December 2026

The graph and timeline were previously still showing static fixture data even when the session was connected. They now use the backend analysis endpoints in connected mode; demo mode continues to use clearly labelled synthetic data.

- [x] Graph reads persisted evidence/indicator nodes and exact-match edges from the API.
- [x] Graph has separate loading, error and empty states.
- [x] Timeline reads parser-derived events from completed processing runs.
- [x] Timeline displays UTC time, evidence reference, source file, line, run, digest and timestamp assumptions.
- [x] Browser acceptance tests added for both connected screens.
- [ ] Verify the new tests on a fresh successful CI run.
- [ ] Add further connected E2E for findings/reviewer/report flows and responsive/accessibility QA.
