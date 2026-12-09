# TRACE-DF Frontend Implementation Plan

## Repository baseline

- Repository: `vagiiii/minor`
- Default branch at audit: `main`
- Baseline commit: `ffd8cdf3a57a6c21b4e2aad8e3b644fd0c274b3c`
- Baseline contents: `README.md` only.
- No frontend source, package manifest, backend source, tests, or CI workflows were present at the time of audit.
- The README describes NEXORA as an academic digital-forensics platform. The newer team decision is React frontend with Java/Spring Boot backend; confirm this stack in the main project specification before implementation.

## Product direction

Experimental futuristic digital-forensics experience with cinematic motion, but with professional readability and evidence integrity as non-negotiable requirements.

### Experience areas to cover

1. Authentication and onboarding.
2. Investigation command centre.
3. Case creation, management, and closure.
4. Evidence acquisition and registration.
5. Evidence integrity verification and hash records.
6. Metadata extraction and forensic artifact analysis.
7. AI-agent orchestration and task/output review.
8. Evidence/entity relationship intelligence graph.
9. Timeline reconstruction and event correlation.
10. Investigator review, findings, and report generation.
11. Audit trail, chain of custody, and administration.

These are planned product areas, not claims that they are implemented.

## Visual system

- Deep obsidian and graphite foundations.
- Restrained electric cyan and ultraviolet accents.
- High-contrast, readable technical typography.
- Layered surfaces, precise borders, controlled depth and lighting.
- Consistent status semantics for pending, processing, verified, warning, failed, and completed states.
- Responsive layouts for desktop, tablet, and mobile.
- Motion must clarify application state rather than disguise it.

## Motion architecture

- Motion for React: default component transitions, gestures, and micro-interactions.
- GSAP: complex, explicitly choreographed sequences only.
- React Three Fiber / Three.js: isolated 3D scenes where depth materially improves investigation understanding.
- Rive: state-driven specialist illustrations and animated assets.
- CSS: lightweight transitions and focus/hover states.
- Avoid multiple animation engines controlling the same element.

### Required motion safeguards

- Respect `prefers-reduced-motion`.
- Provide a reduced-motion mode in application preferences.
- Avoid motion that blocks essential tasks.
- Pause or reduce ambient effects when the page is hidden or performance is constrained.
- Keep keyboard focus visible through transitions.
- Never make an animation the only way to communicate status.

## Forensic correctness requirements

- Never fabricate evidence, analysis results, hashes, agent progress, or investigation findings.
- Processing indicators must reflect real backend state.
- Hashes, timestamps, provenance, and custody records must remain legible and copyable.
- Preserve source evidence and distinguish original artifacts from derived artifacts.
- Clearly distinguish verified facts, machine-generated suggestions, and investigator conclusions.
- Provide source/evidence traceability for AI-assisted findings.
- Do not imply that hashing or blockchain alone establishes authenticity or legal admissibility.

## Implementation phases

### Phase 0 — Specification and repository audit
- Reconcile the README, approved synopsis, and current team roadmap.
- Confirm React version, build tooling, backend API contracts, auth model, and persistence.
- Inventory routes, user roles, feature states, and data models.
- Define acceptance criteria for every workflow.

### Phase 1 — Design system
- Define design tokens, typography, spacing, layout, iconography, and responsive breakpoints.
- Build accessible primitives and reusable data visualisations.
- Define motion tokens and reduced-motion variants.

### Phase 2 — Animation prototypes
- Prototype the case-entry transition, evidence-ingestion lifecycle, AI-agent status visualisation, and investigation graph.
- Profile performance before reusing effects across the application.
- Keep all prototype data clearly labelled as sample/demo data.

### Phase 3 — Product workflows
- Implement authentication, dashboard, case management, evidence laboratory, agent workspace, graph, timeline, findings, reports, and administration.
- Build empty, loading, error, success, and permission-denied states for each feature.

### Phase 4 — Backend integration
- Integrate documented Spring Boot APIs.
- Use real server-side job states and events.
- Add cancellation/retry handling where supported.
- Validate authorization and error paths.

### Phase 5 — Verification
- Type checking and linting.
- Unit and component tests.
- Integration tests against a controlled backend/test double.
- End-to-end tests for critical workflows.
- Responsive and browser checks.
- Accessibility checks including keyboard navigation and reduced motion.
- Performance profiling for 3D scenes and graph rendering.

## Merge policy

- Work on feature branches; do not commit directly to `main`.
- Keep pull requests small and reviewable.
- Never merge code claiming to be verified until the project's actual checks have run successfully.
- Record executed commands, environment, and outcomes in the pull request.
- Do not commit credentials, API keys, real evidence, private case data, or generated secrets.

## Immediate next step

Create the actual frontend application foundation only after confirming the intended stack and the available local/CI execution environment. This repository currently contains documentation only, so there is no existing application to safely modify or test.
