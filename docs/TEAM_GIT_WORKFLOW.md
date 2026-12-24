# TRACE-DF — Team Git and integration workflow

This guide reflects the repository after Vaidika's Python backend commit was pushed to main and Vagisha's React frontend is maintained in the frontend feature branch.

## 1. Repository layout and current ownership

Repository: https://github.com/vagiiii/minor

- main contains Vaidika's initial Python/Flask backend at the repository root.
- feature/trace-df-frontend-foundation contains Vagisha's React/TypeScript application, project documentation, backend dependency/test foundation, and integration workflow.
- PR #1 brings the frontend/docs/test foundation into main: https://github.com/vagiiii/minor/pull/1
- Backend source currently lives at repository root (__init__.py, cases.py, evidence.py, etc.); it has not been moved into a backend/ directory.
- Backend stack is Python + Flask + SQLite, not Java/Spring Boot.

## 2. Branch safety rules

- Do not push work directly to main.
- Do not force-push a shared branch.
- Keep frontend and backend tasks in focused feature branches.
- Open pull requests to main and review changes before merging.
- Avoid editing the same shared file at the same time, especially README, API contract and GitHub workflow.
- Never commit credentials, tokens, database files, generated runtime data, private case information or evidence files.

## 3. Vagisha — frontend branch

Continue on the current frontend branch while PR #1 is being reviewed:

    git status
    git fetch origin
    git switch feature/trace-df-frontend-foundation
    git pull origin feature/trace-df-frontend-foundation

Run frontend checks before committing:

    cd frontend
    npm install
    npm run typecheck
    npm run build
    cd ..
    git status
    git add frontend docs README.md .github requirements.txt requirements-dev.txt tests .gitignore
    git commit -m "Describe the frontend or integration change"
    git push origin feature/trace-df-frontend-foundation

PR #1 updates as commits are pushed to its head branch.

## 4. Vaidika — Python backend work

Vaidika's initial Python/Flask implementation has already been pushed to main. She should not recreate a Java backend or create a duplicate backend folder. For subsequent work, create a new branch from the latest main:

    git clone https://github.com/vagiiii/minor.git
    cd minor
    git switch main
    git pull origin main
    git switch -c feature/backend-short-task-name

Work on backend-owned files. The current backend source is at repository root; if the team later decides to move it to backend/, make that a coordinated structural PR with updated imports, package invocation, tests and CI—not an ad-hoc folder move.

Install and test:

    py -3.11 -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements-dev.txt
    pytest -q

After a backend change:

    git status
    git add __init__.py auth.py cases.py custody.py db.py evidence.py forensic.py processing.py analysis.py util.py tests requirements.txt requirements-dev.txt
    git commit -m "Describe the backend change"
    git push -u origin feature/backend-short-task-name

Open a pull request:
- Base: main
- Compare: your feature/backend-short-task-name branch
- Include routes/DTO changes, setup instructions, tests and limitations.
- Request Vagisha's review where frontend behaviour or the API contract changes.

## 5. Current integrated application architecture (17 December 2026)

The current development branch contains the integrated application. The backend is Python/Flask with SQLite and lives at the repository root; the frontend is React/TypeScript under `frontend/`. Do not recreate a Java/Spring backend or copy the frontend into a separate repository.

Current integrated workflow:
1. Authenticated investigator opens the React workspace and accesses permitted cases through the Flask API.
2. Evidence is streamed to quarantine; the server computes SHA-256, records metadata and custody events, and stores the original separately from derived artifacts.
3. A background processing job is queued and consumed by the worker. Runs, artifacts, parser provenance and limitations are persisted.
4. Timeline, exact-match correlation and graph views use persisted extracted artifacts.
5. Analyst-assist tasks are read-only; generated observations require exact source references and human review.
6. Findings, reviewer decisions and versioned report snapshots/exports are persisted.

Use synthetic training evidence only. The present queue, parser and storage implementation is not a production forensic evidence platform.

## 6. Current branch and pull request status

- Stable base: `main`.
- Integrated development branch: `work/trace-df-auth-and-ux`.
- Integration PR: [PR #4](https://github.com/vagiiii/minor/pull/4), currently open and draft.
- Earlier integration PR: [PR #3](https://github.com/vagiiii/minor/pull/3), also open. It overlaps the same application history; do not merge both without reviewing their ancestry and file changes.
- The current development branch is reported as 440 commits ahead and 2 behind `main` (17 December 2026). GitHub reports it as diverged/not mergeable. Do not force-push or merge automatically.
- Keep all implementation commits on the development branch until branch ancestry is reconciled and the full CI suite passes.

Before reconciling:
```bash
git fetch origin
git switch work/trace-df-auth-and-ux
git status
git log --oneline --graph --decorate --left-right origin/main...HEAD
git diff --stat origin/main...HEAD
```

Resolve the two-commit divergence only after inspecting the exact commits and conflicts. Prefer a normal merge of the latest main into the feature branch when appropriate; never use `git reset --hard` or force-push a shared branch.

## 7. API, evidence and security rules

- The Flask API is authoritative for IDs, roles, status transitions, timestamps, hashes, processing output and custody.
- Frontend DTO mapping belongs in `frontend/src/apiClient.ts`; do not invent server fields.
- Preserve original evidence. Derived artifacts must retain evidence/run provenance.
- Never commit real evidence, PCAPs, disk images, memory dumps, SQLite runtime data, secrets, access tokens or private case data.
- Parser inputs are untrusted. Current parsing is bounded but is not isolated in a hardened sandbox.
- Chain-of-custody hash links are application-level tamper evidence, not a digital signature or independently trusted timestamp.
- LLM synthesis is optional, server-configured and read-only; human review is mandatory.
- Do not describe the application as production-ready until encryption/key management, immutable storage, backup/restore, parser isolation, operational monitoring, threat modelling and formal security review are complete.

## 8. Definition of done and remaining release gates

- [x] React/Flask integration and authenticated case workflows.
- [x] Evidence intake, SHA-256 integrity checks and custody history.
- [x] Background processing worker, persisted runs and bounded parsers.
- [x] Timeline, exact-match correlation, graph, findings and report exports.
- [x] Backend tests, Python compilation, frontend typecheck/build and documentation CI jobs have passed on the most recent observed run.
- [~] Browser E2E: observed run had 7 passed and 1 failed (case lifecycle row did not refresh after status change); refresh fix and newer assignment/removal/closure tests await a fresh CI run.
- [x] Case-list pagination/search/filter/sort UI and backend.
- [x] Administrator case-member listing, assignment and removal UI/API.
- [x] Explicit case-closure confirmation UI; [ ] full closure checklist/sign-off remains outstanding.
- [ ] Agent-output review/annotation and connected graph/timeline E2E coverage.
- [ ] Reconcile main/feature branch divergence safely.
- [ ] Run the full CI suite successfully on the final reconciled head.
- [ ] Complete formal security, accessibility, performance, deployment and backup/restore reviews.

