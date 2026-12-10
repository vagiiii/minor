# TRACE-DF Frontend Implementation Plan — Vagisha

**Owner:** Vagisha Goyal  
**Stack:** React, TypeScript, Vite, Motion for React, Lucide  
**Backend partner:** Vaidika Rai — Java / Spring Boot  
**Design direction:** experimental futuristic, high-impact cinematic motion, applied consistently across the complete application.

For overall two-person sequencing, see [TEAM_ROADMAP.md](TEAM_ROADMAP.md). For endpoint shapes, see [API_CONTRACT_DRAFT.md](API_CONTRACT_DRAFT.md).

## 1. Current frontend baseline

The repository contains a React + TypeScript + Vite application and a first command-centre prototype.

Existing foundation:
- React application entry point and Vite configuration.
- TypeScript strict checking.
- Motion for React and Lucide icons.
- Dark visual foundation with responsive layout rules.
- Command-centre prototype with navigation, sample metrics, activity, relationship graph, and lifecycle visual.
- Reduced-motion CSS and Motion preference hook.

Not yet implemented as real product workflows:
- Routing and dedicated pages for every module.
- Real authentication/session integration.
- Case CRUD against the backend.
- Evidence upload/storage/integrity processing.
- Parser job status and artifact explorer.
- Real agent task execution and outputs.
- Persistent graph and timeline data.
- Findings, report export, and audit integration.

All current dashboard values/events/nodes are demo data and must remain visibly identified as such until replaced by API data.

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
10. Integrate with Vaidika's documented Java APIs.

## 3. Screen and route inventory

| Screen | Main route | Primary UI responsibilities |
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

**Acceptance:** every route has consistent shell, responsive behaviour, keyboard focus, and documented visual tokens.

### FE-02 — Cinematic motion foundation
- Use Motion for React as the default animation layer.
- Use GSAP only for sequences requiring timeline choreography.
- Use React Three Fiber only for isolated 3D scenes where it helps explain investigation context.
- Use Rive only for specialised state-driven animation assets.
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

## 8. Immediate priority order for Vagisha

1. Establish routing and shared app shell.
2. Build the dedicated Cases screen and case detail workspace.
3. Build Evidence Lab UI and chain-of-custody presentation against the agreed draft contract.
4. Build the forensic artifact explorer.
5. Build AI Operations and its input/output review surfaces.
6. Build the Intelligence Graph and Timeline.
7. Build Findings, Reports, and Audit screens.
8. Integrate each module incrementally as Vaidika's endpoints become available.
9. Complete accessibility, responsiveness, visual regression, and end-to-end validation.

Do not begin all screens as disconnected mockups. Each page should use shared components, agreed domain types, and the same state/error conventions.
