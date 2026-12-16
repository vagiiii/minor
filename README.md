# TRACE-DF
### Evidence-Centric Digital Forensics & Investigation Intelligence Platform

**Beyond Evidence. Towards Intelligence.**

TRACE-DF is an academic cybersecurity project exploring an evidence-centred, case-based digital-forensics workflow. The project aims to help investigators organise cases, preserve digital evidence, examine supported artifacts, correlate indicators, reconstruct timelines and document investigative activity.

> **Project status:** Under development. The repository's `main` branch currently contains an initial Python/Flask backend. The React/TypeScript frontend prototype is being developed separately in [PR #1](https://github.com/vagiiii/minor/pull/1). The two are not yet integrated into a tested end-to-end application.
>
> **Academic session:** 2026–2027  
> **Domain:** Cybersecurity · Digital Forensics · Investigation Intelligence

---

## 1. Project objective

Digital investigations can involve evidence from many devices, formats and sources. Investigators need to preserve source material, understand where extracted artifacts came from, examine relationships, review possible correlations and maintain a defensible record of actions.

TRACE-DF is intended to support this workflow:

1. Create and manage an investigation case.
2. Register evidence and preserve the original source material.
3. Calculate and record a trusted integrity digest.
4. Process supported formats and retain processing provenance.
5. Review extracted artifacts and time-based events.
6. Explore cross-evidence indicators and relationships.
7. Record investigator decisions and findings.
8. Prepare structured reports and maintain case history.

This is the intended product workflow. Not every capability is implemented.

## 2. Current repository state

The current `main` branch contains an initial Flask backend at the repository root:

| Area | Current state | Boundary |
|---|---|---|
| Python API | Flask application factory and JSON API blueprints | Initial implementation; not production deployed |
| Database | SQLite schema | No migration framework or production database deployment |
| Authentication | Bearer-token checks and CLI user creation | No browser login, token expiry, revocation or refresh API |
| Case management | Create, list, read, status transitions, manifest and activity routes | No general case editing, assignment, pagination or case-level ACLs |
| Evidence intake | Multipart upload to a quarantine directory | Development implementation; security hardening still required |
| Integrity | SHA-256 acquisition digest and re-verification | Detects changes to stored originals; does not establish authenticity/admissibility |
| Chain of custody | Hash-linked event records and verification | Application log, not blockchain or digitally signed evidence |
| Processing | File identification and deterministic text indicator/timestamp extraction | Narrow support; not full disk, memory or PCAP parsing |
| Timeline | Events derived from supported completed processing artifacts | Limited to what the current parser extracts |
| Correlation | Exact indicator type/value matches across evidence items | A match is a lead for review, not proof of a relationship |
| Graph | Evidence and shared-indicator nodes/edges | No graph database or semantic entity-resolution engine |
| AI agents | Not implemented | No agent orchestration or model execution |
| Findings and reports | Not implemented as backend workflows | No finding approval or report-generation/export APIs |
| Frontend | React/TypeScript prototype in PR #1 | Not yet part of `main` and not connected to Flask |

## 3. Technology stack

| Layer | Technology currently present |
|---|---|
| Frontend prototype | React 19, TypeScript, Vite |
| Frontend motion | Motion for React |
| Frontend icons | Lucide React |
| Backend | Python, Flask and Click |
| Database | SQLite |
| Integrity digest | Python `hashlib`, SHA-256 |
| Backend API | Flask JSON endpoints and multipart evidence upload |

The backend implementation is **Python/Flask, not Java/Spring Boot**. The frontend uses React and TypeScript. These are independent code areas until API authentication, DTOs and integration are agreed and tested.

Technologies such as Volatility 3, The Sleuth Kit, a graph database, an AI orchestration framework, Docker and external AI services are candidates for future evaluation. They are not represented as installed or integrated in the current backend.

## 4. Current Python API

The Flask application factory is `create_app` in the repository-root Python package. The current API prefix is `/api`.

| Method | Endpoint | Current purpose |
|---|---|---|
| GET | `/api/health` | Public health check |
| POST | `/api/cases` | Create a case |
| GET | `/api/cases` | List cases |
| GET | `/api/cases/{case_id}` | Retrieve a case |
| PATCH | `/api/cases/{case_id}/status` | Apply an allowed case status transition |
| GET | `/api/cases/{case_id}/manifest` | Evidence manifest and digest |
| GET | `/api/cases/{case_id}/activity` | Case activity/custody records |
| POST | `/api/evidence/upload` | Multipart evidence upload using `case_id` and `file` |
| GET | `/api/evidence` | List evidence, optionally filtered by `case_id` |
| GET | `/api/evidence/{evidence_id}` | Retrieve evidence metadata |
| POST | `/api/evidence/{evidence_id}/verify` | Re-hash the stored original and record the result |
| GET | `/api/evidence/{evidence_id}/custody` | Evidence custody history |
| POST | `/api/processing` | Run a supported processing profile |
| GET | `/api/processing` | List processing runs |
| GET | `/api/processing/{run_id}` | Retrieve a processing run |
| GET | `/api/artifacts` | List artifacts for an evidence item or processing run |
| GET | `/api/timeline?case_id=...` | Build a timeline from extracted events |
| GET | `/api/correlation?case_id=...` | Return exact cross-evidence indicator matches |
| GET | `/api/graph?case_id=...` | Return evidence/indicator nodes and edges |
| GET | `/api/custody/verify` | Verify the hash-linked custody sequence |

All routes except `GET /api/health` require a bearer token. User roles currently defined in code are `admin`, `investigator` and `reviewer`. Users and tokens are created through a Flask CLI command; the backend does not yet expose a browser login/session API.

### Case lifecycle

The backend case statuses are:

- `open`
- `in_progress`
- `under_review`
- `closed`
- `archived`

The API enforces a transition table. The frontend prototype currently has its own local demonstration labels; a deliberate mapping is required before integration.

## 5. Current forensic processing boundaries

The current deterministic processor can identify a number of file signatures and extract pattern-based indicators and timestamps from supported UTF-8 text.

It can identify formats including common images/documents, ZIP containers, PE/ELF executables, SQLite, gzip, PCAP/PCAPNG and EWF. Identification does not mean the file is fully parsed.

The current source explicitly requires specialist adapters for full EWF/PCAP handling. Full disk-image parsing, memory analysis with Volatility 3, full PCAP analysis, broad structured-log support and AI-assisted analysis are not implemented.

Exact indicator matches and extracted timestamps should be treated as investigative leads. They must retain source references and be reviewed by an investigator.

## 6. Evidence integrity and responsible handling

The current backend calculates SHA-256 during evidence acquisition, stores uploaded files in a quarantine directory, and can re-hash the stored original during a later integrity check.

The custody implementation links each event to the previous event hash. This is a hash-linked application log. It is **not blockchain**, a digital-signature system or an externally anchored ledger.

Before real evidence is ever handled, the system requires reviewed access control, private storage, secure configuration, upload failure cleanup, transaction/concurrency design, encryption and backup policy, retention/deletion policy, monitoring and deployment hardening.

**Use synthetic training files only. Do not upload real, confidential or personal forensic evidence to the current development build.**

## 7. Frontend prototype

The React frontend is currently developed on [`feature/trace-df-frontend-foundation`](https://github.com/vagiiii/minor/tree/feature/trace-df-frontend-foundation) and proposed for integration through [PR #1](https://github.com/vagiiii/minor/pull/1).

The prototype includes:
- Investigator Dashboard and multi-case register.
- Case-specific workspace routes and ten module sections.
- Local create/edit/status interactions for demonstration records.
- Sample graph exploration with node search, type filtering, zoom and an inspector.
- Metadata-only local evidence drafts.
- Motion-based page transitions and responsive layouts.

The frontend is not yet connected to the Flask backend. Its browser-local demo records are not the shared case database. The evidence draft UI does not upload or hash file bytes.

## 8. Team ownership

| Team member | Responsibility |
|---|---|
| Vagisha Goyal — 0827CY241071 | React/TypeScript frontend, UI/UX, animation, accessibility and frontend integration |
| Vaidika Rai — 0827CY241072 | Python/Flask backend, data model, API, evidence handling, processing and backend tests |
| Shared | Requirements, API contract, security review, integration testing and final acceptance |

**Project guide:** Prof. Sweta Gupta  
**Institution:** Acropolis Institute of Technology and Research  
**Department:** CSIT · Cybersecurity  
**Academic session:** 2026–2027

## 9. Research foundations

The design is informed by established digital-forensics guidance and standards, including:

- NIST SP 800-86, *Guide to Integrating Forensic Techniques into Incident Response*.
- RFC 3227, *Guidelines for Evidence Collection and Archiving*.
- CASE — Cyber-investigation Analysis Standard Expression.
- UCO — Unified Cyber Ontology.
- Relevant forensic tool documentation, including The Sleuth Kit and Volatility 3.

These are research and design references. Listing a standard or tool does not imply that a corresponding integration exists in the current code.

---

*TRACE-DF is an academic project under development. The repository contains an initial Python/Flask backend and a separately developed frontend prototype; it is not a production-ready forensic platform.*
