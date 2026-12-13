# TRACE-DF
### Evidence-Centric Digital Forensics & Investigation Intelligence Platform

**Beyond Evidence. Towards Intelligence.**

TRACE-DF is an academic cybersecurity project exploring a case-centred digital-forensics workflow. The repository now contains two independently developed parts: a React/TypeScript frontend prototype on the frontend feature branch and an initial Python/Flask backend implementation on `main`.

> **Project status:** Under development. The Python/Flask API foundation exists on `main`; the React investigator workspace is in PR #1. They are not yet connected into a tested end-to-end application.
>
> **Academic session:** 2026–2027  
> **Domain:** Cybersecurity, digital forensics and investigation intelligence.

---

## 1. Project goals

The project is intended to support investigators in organising cases, preserving digital evidence, extracting supported artifacts, exploring relationships, reconstructing timelines, reviewing findings and documenting investigation activity.

The intended investigation lifecycle is:

1. Create and manage an investigation case.
2. Register evidence and preserve the original file.
3. Calculate and record a server-side integrity digest.
4. Process supported file formats and retain processing provenance.
5. Explore extracted artifacts and time-based events.
6. Review cross-evidence indicators and relationships.
7. Record investigator decisions and produce reports.
8. Maintain case history and evidence chain-of-custody records.

Not every step is implemented. The current implementation and limitations are documented below.

## 2. Repository implementation status

| Area | Current state | Important boundary |
|---|---|---|
| React application | Present on `feature/trace-df-frontend-foundation` | Frontend prototype; not yet connected to the Flask APIs |
| Investigator dashboard | Frontend prototype | Metrics and case lists use browser-local demonstration records |
| Cases log and case workspaces | Frontend prototype | Demo records use localStorage; not the backend database |
| Python API | Present on `main` | Initial Flask application and API modules |
| Database | SQLite schema in backend code | No migration framework or production database deployment |
| Authentication | Backend bearer-token checks and CLI user creation | No browser login/session/token-management API |
| Evidence acquisition | Multipart upload, quarantine storage and SHA-256 calculation | Local-development implementation; production storage/security review required |
| Integrity re-check | Re-hashes the stored original and compares digests | Does not independently establish authenticity or legal admissibility |
| Chain of custody | Append-only-style, hash-linked event records with verification function | Not a blockchain; no external anchoring or digital signatures |
| Forensic processing | File identification, text indicators and supported timestamp extraction | Disk images, memory dumps and PCAP/EWF are not fully parsed |
| Timeline | API derives events from completed processing artifacts | Only events extracted by the implemented text parser are available |
| Correlation | Exact indicator matching across evidence items in a case | A shared string does not prove a real-world relationship |
| Graph | API returns evidence and shared-indicator nodes/edges | No graph database or advanced entity-resolution engine |
| AI agents | Not implemented | No model orchestration, agent workers or AI-generated conclusions |
| Findings and reports | Not implemented as backend workflows | No finding review API or report-generation/export service |
| Automated tests | Initial backend pytest suite and frontend CI are being added in the frontend integration PR | Confirm the latest PR checks before treating tests as passed |
| Deployment | Not implemented | No production deployment, secrets management or operational runbook |

The backend source currently lives at the repository root on `main` (for example `__init__.py`, `cases.py`, `evidence.py`, `processing.py`). The frontend lives under `frontend/` on the frontend feature branch. The intended integrated repository layout is described in [docs/TEAM_GIT_WORKFLOW.md](docs/TEAM_GIT_WORKFLOW.md).

## 3. Actual technology stack

| Layer | Technology currently present |
|---|---|
| Frontend | React 19, TypeScript, Vite |
| Frontend motion | Motion for React |
| Frontend icons | Lucide React |
| Backend | Python, Flask and Click |
| Database | SQLite |
| Evidence digest | Python `hashlib`, SHA-256 |
| Backend tests | pytest (test foundation added in the frontend integration branch) |
| API style | Flask JSON endpoints |
| Candidate future components | Specialist forensic parsers, AI services, graph database and container deployment; none should be treated as installed or operational until selected and tested |

**The backend is Python/Flask, not Java/Spring Boot.** The older team documents that specified Java/Spring Boot are now being corrected to reflect the code Vaidika has pushed. The current backend version and dependency bounds are recorded in `requirements.txt`.

## 4. Python backend: current API surface

The initial Flask application factory is `create_app` in the repository-root package.

| Endpoint | Purpose | Current behaviour |
|---|---|---|
| `GET /api/health` | Health check | Public health response |
| `POST /api/cases` | Create a case | Investigator/admin role required |
| `GET /api/cases` | List cases | Authenticated user |
| `GET /api/cases/{case_id}` | Read case | Authenticated user |
| `PATCH /api/cases/{case_id}/status` | Change status | Enforces the backend transition table |
| `GET /api/cases/{case_id}/manifest` | Evidence manifest | Returns evidence metadata and a manifest digest |
| `GET /api/cases/{case_id}/activity` | Case custody/activity records | Returns recorded case events |
| `POST /api/evidence/upload` | Upload evidence | Multipart form with `case_id` and `file`; investigator/admin role required |
| `GET /api/evidence` | List evidence | Optional `case_id` filter |
| `GET /api/evidence/{evidence_id}` | Read evidence metadata | Authenticated user |
| `POST /api/evidence/{evidence_id}/verify` | Re-check file integrity | Re-hashes the quarantined original |
| `GET /api/evidence/{evidence_id}/custody` | Evidence custody history | Returns events for the evidence item |
| `POST /api/processing` | Run a processing profile | Profiles: `identify`, `indicators`, `full`; refuses processing if integrity check fails |
| `GET /api/processing` | List processing runs | Optional evidence filter |
| `GET /api/processing/{run_id}` | Read a processing run | Includes artifact counts and limitations |
| `GET /api/artifacts` | List artifacts | Requires `evidence_id` or `run_id`; supports type/limit/offset filters |
| `GET /api/timeline?case_id=...` | Timeline from extracted log events | Supports ISO timestamp range and evidence filter |
| `GET /api/correlation?case_id=...` | Cross-evidence exact-indicator matches | Matches indicator type/value across at least two evidence items |
| `GET /api/graph?case_id=...` | Relationship response | Evidence nodes linked to shared-indicator nodes |
| `GET /api/custody/verify` | Verify the hash-linked custody sequence | Reports validity and first invalid event |

All endpoints other than `GET /api/health` require a bearer token. Tokens are currently created through the Flask CLI, not through a browser login endpoint:

- Roles present in code: `admin`, `investigator`, `reviewer`.
- Write access is restricted to investigator/admin for the operations that use the `WRITE` role tuple.
- Reviewer users can read protected resources and perform evidence integrity re-checks.
- The plaintext token is printed once by the CLI; store it securely and never commit it.

Case status values in the backend are `open`, `in_progress`, `under_review`, `closed`, and `archived`. The transition table is enforced by the API. The frontend demo currently uses different labels and needs a deliberate DTO/status mapping before integration.

## 5. What the forensic processor actually supports

The current deterministic processor can:

- Identify several file types from leading magic bytes (including common image/document/container signatures, executables, SQLite, gzip, PCAP/PCAPNG and EWF).
- Extract pattern-based IPv4, URL, email and 64-character SHA-256 indicators from supported UTF-8 text.
- Extract timestamps from supported ISO-8601 and syslog-style text lines.
- Record processing profile, tool version, configuration, artifacts and limitations.
- Refuse to process an evidence item if its stored original no longer matches its acquisition digest.

It does **not** perform full forensic parsing of disk images, memory images, PCAP/PCAPNG or EWF. The code explicitly identifies these formats and reports that specialist adapters are required. UTF-16 logs are not supported by the current text parser. Pattern matches are leads for investigator review, not proof.

The current graph and correlation endpoints use stored artifacts and exact indicator matches. They do not run AI reasoning, semantic entity resolution or a graph database.

## 6. Evidence integrity and custody boundaries

The current evidence upload code streams files into a quarantine directory, calculates SHA-256 during acquisition, identifies file type from content, records metadata and adds custody events. The configured maximum request size is 512 MiB; text processing is capped at 50 MiB. A later integrity check re-hashes the stored original.

Custody events include the previous event hash and a hash of the new event payload. This is a **hash-linked, tamper-evident application log**, not a blockchain, digital signature system or externally anchored ledger. The current lock is process-local; a production multi-worker deployment needs a database-level transaction/locking design.

Before real evidence is handled, the team must implement and review secure deployment, access control, storage permissions, encryption-at-rest requirements, backup/restore, retention/deletion policy, audit monitoring, concurrency behaviour and incident response. Do not use real or confidential case material with the current development build.

## 7. Known product and integration gaps

These are confirmed gaps from inspecting the code and current frontend:

1. **Project identity:** `main` previously contained a README titled NEXORA while the active product and frontend are named TRACE-DF. This README adopts TRACE-DF consistently; both teammates should confirm the final project name.
2. **Frontend/backend contract mismatch:** frontend demo IDs, status names, ownership fields and evidence state labels do not match the Flask response models. The API contract must be rewritten from the actual Flask implementation.
3. **Authentication integration:** the frontend has no login/session flow and the backend exposes no login/token-revocation endpoint. A secure development authentication workflow must be agreed before protected API integration.
4. **Case management:** backend currently supports create/list/read and status transitions, but not general case editing, investigator assignment, pagination or case-level permissions.
5. **Evidence UX/API:** frontend's evidence form currently saves metadata-only local drafts. It must be replaced with a real multipart API client, upload progress/error handling and backend-returned digest/custody details.
6. **Processing:** the current processor is deterministic and narrow. Specialist parsers and validated adapters remain future work.
7. **AI, findings and reports:** no AI execution, finding review, report composition or export backend APIs are implemented.
8. **Testing and operations:** backend dependency management, automated tests, CI, database migration strategy, deployment and operational documentation are being added/defined; do not claim production readiness.

See [docs/BACKEND_IMPLEMENTATION_AUDIT.md](docs/BACKEND_IMPLEMENTATION_AUDIT.md), [docs/API_CONTRACT_DRAFT.md](docs/API_CONTRACT_DRAFT.md), and [docs/FRONTEND_IMPLEMENTATION_PLAN.md](docs/FRONTEND_IMPLEMENTATION_PLAN.md).

## 8. Run the frontend prototype

Requirements: Node.js 22 and npm.

```powershell
git clone https://github.com/vagiiii/minor.git
cd minor
git fetch origin
git switch feature/trace-df-frontend-foundation
git pull origin feature/trace-df-frontend-foundation

cd frontend
npm install
npm run typecheck
npm run build
npm run dev
```

Open the local URL printed by Vite. The frontend currently uses illustrative browser-local data and is not connected to the backend API.

## 9. Run the Python backend locally

The backend source currently lives at the repository root on `main`. The example below assumes the repository folder is named `minor` and uses Windows PowerShell.

```powershell
git clone https://github.com/vagiiii/minor.git
cd minor
git switch main
git pull origin main

py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Keep runtime database and quarantine files inside the repository's ignored data folder.
$env:TRACEDF_DATA = (Join-Path $PWD "data")

# Run Flask from the parent directory so the repository root is importable as a package.
cd ..
flask --app minor:create_app run --debug
```

The API is available at `http://127.0.0.1:5000`; its public health check is `GET /api/health`.

In a second PowerShell terminal, from the parent directory:

```powershell
flask --app minor:create_app create-user vagisha investigator
```

The command prints a bearer token once. Keep it private; do not place it in source code, screenshots, chat, README files or Git. For development tests, use generated synthetic fixtures only.

## 10. Validation

Frontend checks:

```powershell
cd frontend
npm install
npm run typecheck
npm run build
```

Backend checks (from the repository root, after installing development requirements):

```powershell
pip install -r requirements-dev.txt
pytest -q
```

The GitHub Actions workflow is being extended to run both frontend checks and backend tests on pull requests. Check the latest run rather than assuming an earlier run covers a newer commit.

## 11. Team ownership and repository workflow

| Team member | Current ownership |
|---|---|
| Vagisha Goyal — 0827CY241071 | React/TypeScript frontend, UI/UX, animation, accessibility and frontend integration |
| Vaidika Rai — 0827CY241072 | Python/Flask backend, data model, API, evidence handling, processing and backend tests |
| Shared | Requirements, API/DTO contract, security review, integration tests and final acceptance |

**Guide:** Prof. Sweta Gupta.  
**Institution:** Acropolis Institute of Technology and Research.  
**Department:** CSIT, Cybersecurity.  
**Academic session:** 2026–2027.

Use focused feature branches and pull requests. Do not push new work directly to `main`. Follow [docs/TEAM_GIT_WORKFLOW.md](docs/TEAM_GIT_WORKFLOW.md) for the current branch and integration procedure.

## 12. Research foundations

The project uses established digital-forensics guidance as design references, including NIST SP 800-86, RFC 3227, CASE/UCO and relevant forensic tool documentation. These references guide requirements; mentioning a standard or tool does not mean a corresponding integration is already implemented.

---

*TRACE-DF is an academic project under development. The repository contains prototype code and an initial backend implementation, not a production-ready forensic platform. All demonstrations should use synthetic test material.*
