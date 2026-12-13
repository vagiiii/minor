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

## 5. How frontend and backend work combine

Both parts are in one Git repository. They do not need to be manually copied into each other's folders.

1. Vagisha develops frontend code on the frontend branch and updates PR #1.
2. Vaidika develops backend code on her own feature branch and opens a separate PR to main.
3. Each PR is reviewed and passes the applicable CI checks.
4. Once PR #1 is merged, main contains the React frontend and Python backend together.
5. Vaidika's future backend PRs add changes to the shared backend code; Vagisha's frontend PRs consume the approved API contracts.
6. Integrate one vertical slice at a time, beginning with case list/create/read, then evidence upload/hash/custody, then processing, timeline and graph.

## 6. Updating a feature branch after main changes

After a PR is merged to main:

    git fetch origin
    git switch main
    git pull origin main
    git switch feature/trace-df-frontend-foundation
    git merge main

For Vaidika, replace the last branch name with her current backend feature branch. Resolve conflicts in VS Code, run all relevant tests, then commit and push the merge.

Do not use git reset --hard or git push --force to hide conflicts. If a shared file conflicts, coordinate and preserve both sets of required changes.

## 7. API contract and integration rules

The Flask backend currently uses unversioned /api routes, bearer tokens created via a CLI command, and SQLite. The frontend demo's IDs/statuses/fields do not yet match the Flask DTOs.

Before integration:
- Vaidika confirms request/response shapes, validation, roles and status transitions from actual route implementations.
- Vaidika publishes OpenAPI documentation for the real routes.
- Vagisha maps server DTOs into typed frontend models and implements request/error/loading states.
- Both agree on token provisioning for development and a secure production login/identity solution.
- Server responses remain authoritative for IDs, statuses, timestamps, hashes, processing output and custody.

See docs/API_CONTRACT_DRAFT.md and docs/BACKEND_IMPLEMENTATION_AUDIT.md.

## 8. Forensic data safety

Git is not an evidence vault. Do not commit disk images, memory dumps, PCAPs, private evidence, user data, tokens or generated SQLite files. Runtime data is excluded by .gitignore. Use synthetic fixtures for tests and demos only. Production storage, integrity, custody, retention, backup, access control and incident response must be designed and reviewed before real evidence is handled.
