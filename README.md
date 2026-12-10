# TRACE-DF
### Evidence-Centric Digital Forensics & Investigation Intelligence Platform

**Beyond Evidence. Towards Intelligence.**

TRACE-DF is an academic digital-forensics project that aims to bring evidence handling, forensic artifact analysis, investigation timelines, relationship discovery, and AI-assisted investigative support into one case-centred platform.

The platform is being designed around a complete investigation lifecycle: creating a case, registering evidence, preserving and verifying its integrity, extracting and analysing artifacts, connecting entities and events, reviewing findings, producing reports, and closing the case with an auditable history.

> **Project status:** Under development — multi-screen frontend prototype; backend implementation pending  
> **Academic session:** 2026–2027  
> **Domain:** Cybersecurity, Digital Forensics, Artificial Intelligence  
> **Project guide:** Prof. Sweta Gupta

---

## 1. The problem

Digital investigations can involve many files, devices, accounts, logs, timestamps, and other artifacts. When evidence is handled in separate tools and records, investigators may find it difficult to:

- Maintain a consistent record of evidence and its handling history.
- Verify that registered evidence has not changed during later handling.
- Extract and organise metadata and forensic artifacts from different sources.
- Reconstruct events from timestamps spread across multiple artifacts.
- Discover and explain relationships between evidence, entities, and events.
- Track what automated analysis did, what it produced, and which evidence supports a finding.
- Prepare reports that connect conclusions back to their sources.

TRACE-DF proposes a unified workflow to make this information easier to organise, examine, correlate, review, and document.

## 2. Project objectives

1. Provide case-centred management for investigation creation, ownership, progress, review, and closure.
2. Register and organise digital evidence with source details, metadata, and handling history.
3. Calculate and re-check cryptographic hashes for evidence-integrity monitoring.
4. Extract and normalise metadata and forensic artifacts using suitable analysis tools.
5. Reconstruct event timelines and correlate related artifacts.
6. Represent relationships between cases, evidence, entities, and events through an investigation graph.
7. Coordinate AI-assisted analysis tasks with traceable inputs, outputs, and evidence references.
8. Keep investigators in control of validation, interpretation, and final conclusions.
9. Generate structured, evidence-linked investigation reports.
10. Maintain an auditable history of important case and evidence operations.

## 3. Proposed investigation lifecycle

~~~text
CREATE CASE
    |
    v
REGISTER / ACQUIRE EVIDENCE
    |
    v
CALCULATE INTEGRITY HASH + RECORD CUSTODY EVENT
    |
    v
EXTRACT METADATA AND FORENSIC ARTIFACTS
    |
    v
NORMALISE ARTIFACTS AND IDENTIFY ENTITIES
    |
    +----------------------+----------------------+
    |                      |                      |
    v                      v                      v
TIMELINE             RELATIONSHIP GRAPH      AI-ASSISTED TASKS
RECONSTRUCTION       AND CORRELATION         AND ANALYSIS
    |                      |                      |
    +----------------------+----------------------+
                           |
                           v
                  INVESTIGATOR REVIEW
                           |
                           v
                EVIDENCE-LINKED FINDINGS
                           |
                           v
                 REPORT AND CASE CLOSURE
~~~

This is the proposed end-to-end workflow. It describes the intended system and does not imply that every stage is implemented today.

## 4. Core modules and expected responsibilities

| Module | Intended responsibility |
|---|---|
| Authentication and roles | Sign-in, user identity, permissions, and investigator access |
| Case management | Create, assign, update, review, and close investigation cases |
| Evidence management | Register files/artifacts, source information, metadata, and evidence references |
| Integrity and custody | Hash calculation/re-checks and a traceable chain-of-custody event history |
| Forensic processing | Metadata extraction, artifact parsing, normalisation, and processing-job status |
| AI-agent orchestration | Run defined analysis tasks and retain inputs, outputs, status, errors, and evidence references |
| Investigation graph | Represent and explore relationships between evidence, entities, and events |
| Timeline reconstruction | Normalise timestamps, order events, and support event correlation |
| Findings and review | Record investigator-reviewed findings, rationale, and supporting evidence |
| Reporting | Prepare and export structured investigation reports |
| Audit and administration | Record important actions and manage system configuration and access |

## 5. Technology direction

The current team division is:

| Layer | Current direction | Owner |
|---|---|---|
| Frontend | React, TypeScript, Vite | Vagisha Goyal |
| Backend | Java, Spring Boot | Vaidika Rai |
| Frontend/backend communication | Versioned REST API; API contract and OpenAPI specification to be agreed | Shared |
| Data persistence | Select and document relational, file/object, and graph storage based on the approved data model | Vaidika, with shared review |
| Forensic processing | Evaluate suitable parsers/tooling against supported evidence types and the project environment | Vaidika, with shared review |
| AI orchestration | Decide the execution approach and model/provider boundary before implementation | Shared |

Neo4j, specialist forensic utilities, external AI services, Docker, and other infrastructure are candidate technologies where they solve a defined requirement. They are not represented as installed or operational until selected, implemented, and tested. Blockchain is not a prerequisite for the first release; the minimum integrity design is based on cryptographic hashing plus a well-controlled audit/chain-of-custody record.

## 6. Evidence integrity and responsible investigation

TRACE-DF must treat evidence as sensitive, source material—not as ordinary UI content.

- Preserve the original evidence and distinguish it from derived or parsed artifacts.
- Record source details, registration time, responsible user, and relevant handling actions.
- Calculate a cryptographic hash at the trusted backend boundary and retain the algorithm and value.
- Re-check integrity when required and record the result as a new event rather than overwriting history.
- Keep access to evidence and investigation data permission-controlled.
- Make processing failures, incomplete analysis, and uncertainty visible.
- Keep AI-generated suggestions separate from investigator-confirmed findings.
- Link findings to supporting evidence/artifacts and retain the review decision.
- Do not claim that a hash, audit log, or blockchain record alone proves authenticity or legal admissibility.

Real evidence must not be uploaded to the current demo interface. The present frontend prototype is not an operational evidence-handling system.

## 7. Current implementation status

| Area | Status |
|---|---|
| React application shell and dedicated investigator dashboard | Implemented as local demo prototype |
| Multi-case register and case-scoped workspace routes | Implemented with browser-local demo records; not backend persistence |
| Case register search/status filter/sorting, create/edit, assignment and status change with closure confirmation | Implemented with localStorage demo persistence; no server-side case workflow or real investigator identities |
| URL path navigation, direct links, browser back/forward and not-found view | Implemented with lightweight History API routing; authentication guards are not implemented |
| Session-level motion/density preferences and responsive navigation | Implemented; preferences are not persisted |
| Visual system, responsive layout, reduced-motion behaviour, staggered dashboard reveals and enhanced page/case transitions | Initial implementation; supplied Instagram references still need review and exact motion recreation |
| Live case-management API workflows and server persistence | Planned; Java backend required; current case records persist only in this browser |
| Case-scoped evidence metadata draft intake | Implemented as browser-local metadata-only drafts; original files are not uploaded or hashed |\n| Evidence upload and trusted integrity processing | Planned; backend required |
| Forensic parsing and normalisation | Planned; tool selection required |
| AI-agent execution | Planned; orchestration decision and backend required |
| Sample case graph search/type filters/zoom/node inspector | Implemented for one synthetic fixture; no graph API, pan/drag or persistent relationships |
| Timeline reconstruction | Planned |
| Findings and reporting | Planned |
| Java / Spring Boot backend | Not yet present in this repository |
| End-to-end integration | Not yet available |

All values, activity entries, graph nodes, and processing indicators shown in the prototype are illustrative sample data. They must not be interpreted as real investigation results.

## 8. Team ownership

### Vagisha Goyal — Frontend and product experience
- Own the React/TypeScript application, information architecture, visual system, responsive interface, and animations.
- Build the case, evidence, graph, timeline, agent, findings, reporting, and administration experiences.
- Implement typed API clients, form validation, loading/error/empty states, and frontend integration against the agreed API contract.
- Own frontend accessibility, responsive behaviour, visual QA, and browser-level tests.

### Vaidika Rai — Java backend
- Own the Java/Spring Boot application, domain models, persistence, authentication/authorisation, APIs, and backend validation.
- Implement case and evidence lifecycle services, trusted hash processing, and chain-of-custody/audit events.
- Implement forensic processing jobs, artifact normalisation, graph/timeline services, AI task orchestration, and report data services.
- Own backend unit/integration tests, API documentation, and deployment configuration.

Both team members share requirements, API contract decisions, integration testing, security review, and final acceptance. The detailed work breakdown is maintained in [docs/TEAM_ROADMAP.md](docs/TEAM_ROADMAP.md). The practical branch, pull-request and integration instructions are in [docs/TEAM_GIT_WORKFLOW.md](docs/TEAM_GIT_WORKFLOW.md).

## 9. Repository structure

~~~text
.
├── .github/workflows/       # Automated validation
├── docs/
│   ├── TEAM_ROADMAP.md      # Two-person work split and milestones
│   ├── FRONTEND_IMPLEMENTATION_PLAN.md
│   └── API_CONTRACT_DRAFT.md
└── frontend/                # React + TypeScript application
    ├── index.html
    ├── package.json
    └── src/
~~~

The Java backend directory will be added when the backend foundation is created by its owner.

## 10. Run the frontend prototype

**Requirements:** Node.js 22 and npm.

~~~bash
cd frontend
npm install
npm run dev
~~~

Open the local URL printed by Vite.

### Validate and build

~~~bash
cd frontend
npm run typecheck
npm run build
~~~

Navigation now uses lightweight URL paths and browser history for the investigator dashboard, cases log, global modules and case-specific sections. Unknown paths display a not-found page. The case register supports browser-local create/edit/assignment/status changes and requires an explicit confirmation before closing a demo case; these records remain in this browser's localStorage and are not shared or server-persisted. Case workspaces have independent route paths and show case-specific sample evidence/events where fixtures exist. The Intelligence Graph prototype supports node search, type filters, zoom and an inspector for its synthetic graph. The Evidence section can save metadata-only local drafts, including a selected training file's name and size; no file bytes are uploaded, hashed or copied. Motion and density preferences remain in app-level React state until refresh. Evidence, graph, timeline, findings, report and audit data remain illustrative. The interface is not connected to the Java backend. Do not use it to conduct a real investigation or store real evidence.

## 11. Quality and acceptance principles

A feature is not complete merely because its screen exists. It must meet its agreed acceptance criteria.

- Functional behaviour must use real API data once the backend endpoint exists.
- Demo data must be isolated and clearly labelled; it must never silently appear as real data.
- Every important workflow must have loading, empty, success, validation, permission, and failure states.
- Evidence operations must preserve provenance and expose auditable outcomes.
- AI output must be traceable to its task and supporting source artifacts and remain subject to investigator review.
- UI motion must respect reduced-motion preferences and must not obscure evidence or status.
- Frontend and backend changes must pass their respective automated checks before merge.

## 12. Team and academic information

**Institution:** Acropolis Institute of Technology and Research  
**Department:** Computer Science and Information Technology (CSIT)  
**Branch:** Cybersecurity  
**Academic session:** 2026–2027

| Team member | Roll number | Responsibility |
|---|---|---|
| Vagisha Goyal | 0827CY241071 | Frontend, UI/UX, animation, and frontend integration |
| Vaidika Rai | 0827CY241072 | Java / Spring Boot backend |

**Project guide:** Prof. Sweta Gupta

## 13. Research foundations

The project uses established digital-forensics and cyber-investigation work as research references, including:

1. NIST SP 800-86, *Guide to Integrating Forensic Techniques into Incident Response*.
2. RFC 3227, *Guidelines for Evidence Collection and Archiving*.
3. CASE — Cyber-investigation Analysis Standard Expression.
4. UCO — Unified Cyber Ontology.
5. MITRE ATT&CK framework.
6. Casey, E., *Digital Evidence and Computer Crime*.

These references provide research context; the project does not claim conformance or certification merely by referencing them.

---

**Repository:** https://github.com/vagiiii/minor  
**Project status:** Academic prototype under active development.
