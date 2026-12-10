# TRACE-DF — Team Git and integration workflow

This guide is for Vagisha (React/TypeScript frontend) and Vaidika (Java/Spring Boot backend). The aim is to keep the work independent while making integration through GitHub predictable.

## 1. Important terms

- **Repository:** the shared project, `vagiiii/minor`.
- **Branch:** an isolated line of work. A branch lets one person change code without replacing another person's work.
- **Commit:** a saved snapshot of changes on a branch.
- **Push:** sends local commits to GitHub.
- **Pull request (PR):** asks the team to review and merge a branch into another branch.
- **Merge:** brings the reviewed branch changes into the target branch. No manual copy/paste between project folders is needed.

Do not work directly on `main`. Do not force-push a shared branch.

## 2. Current branch situation

- `main` is the default integration branch.
- `feature/trace-df-frontend-foundation` contains Vagisha's current React application, investigator dashboard, multi-case register, case workspaces, and frontend planning documents.
- PR #1 is the frontend foundation PR: https://github.com/vagiiii/minor/pull/1
- The frontend branch is intentionally separate from `main` while it is reviewed.
- The Java backend is not yet present in this branch/repository baseline. Vaidika should create it in a separate `backend/` folder on her own branch.

## 3. Vagisha — continue frontend work

From the repository folder in VS Code terminal:

```powershell
git status
git fetch origin
git switch feature/trace-df-frontend-foundation
git pull origin feature/trace-df-frontend-foundation
```

Work only in frontend-owned paths, primarily `frontend/`. Before pushing:

```powershell
cd frontend
npm install
npm run typecheck
npm run build
cd ..
git status
git add frontend
git commit -m "Describe the frontend change"
git push origin feature/trace-df-frontend-foundation
```

The existing PR #1 updates automatically when new commits are pushed to its head branch.

## 4. Vaidika — create the Java backend branch

First ensure she has **Write** access to the GitHub repository. She can clone the same repository, then create a backend branch from the current `main`:

```powershell
git clone https://github.com/vagiiii/minor.git
cd minor
git switch main
git pull origin main
git switch -c feature/backend-foundation
```

Create the Spring Boot project under:

```text
backend/
```

Keep Java source, Maven/Gradle files, backend tests, application configuration templates and backend documentation in `backend/`. Do not add passwords, API keys, private keys, database dumps or real forensic evidence to Git.

When ready:

```powershell
git add backend
git commit -m "Add Spring Boot backend foundation"
git push -u origin feature/backend-foundation
```

Then on GitHub, open a pull request:
- **Base:** `main`
- **Compare:** `feature/backend-foundation`
- Describe the endpoints, database choice, setup instructions, tests and anything not yet implemented.
- Request Vagisha's review before merging.

## 5. How the two codebases become one application

You do not combine the folders manually. Git does this through reviewed pull requests.

1. Vagisha pushes frontend commits to her frontend branch and keeps PR #1 updated.
2. Vaidika pushes Java commits to her backend branch and opens a separate backend PR to `main`.
3. Both review each other's PRs and check the CI results.
4. Merge the PRs into `main` after review. The repository then contains both `frontend/` and `backend/`.
5. For API integration, Vagisha updates her frontend branch from the newly merged `main`, then implements the typed API client against the agreed OpenAPI contract.
6. Test the complete browser-to-Java workflow before declaring a module complete.

The PRs may be merged independently if their changes are in separate files. If both people edit the same shared file—especially `docs/API_CONTRACT_DRAFT.md`, README or a workflow file—coordinate first and resolve that change in one PR before the other depends on it.

## 6. Updating a feature branch after main changes

After a reviewed PR is merged into `main`, refresh the other local branch. Example for Vagisha:

```powershell
git fetch origin
git switch main
git pull origin main
git switch feature/trace-df-frontend-foundation
git merge main
```

If Git reports conflicts, stop and resolve each marked file in VS Code. Then run the frontend checks and commit the merge. Do not delete conflict markers by guessing, and do not use `git reset --hard` or `git push --force` to make a conflict disappear.

Vaidika follows the same process on `feature/backend-foundation`, running backend tests after merging `main`.

## 7. API agreement before integration

The endpoint and DTO shapes in `docs/API_CONTRACT_DRAFT.md` are proposals, not an implemented service. Before connecting a frontend feature:

- Vaidika confirms the route, request/response DTOs, validation rules, permissions and status transitions.
- Vaidika publishes or updates the OpenAPI specification and provides a working local example.
- Vagisha maps the approved contract into TypeScript types and the API client.
- Both agree on success, empty, validation, forbidden, not-found, server-error and retry behaviour.
- Test one complete vertical slice before adding another.

Recommended first slice: login/session (once approved), list cases, create a case, read a case, update case details. Next: register evidence metadata and upload using server-side storage/hash services.

## 8. Definition of done for a PR

- The branch contains only its intended work.
- Setup and run instructions are included.
- Relevant tests, type-checks and production builds pass.
- No secrets, personal evidence or generated build directories are committed.
- Demo fixtures are labelled and not represented as real investigation records.
- The PR explains what is implemented and what remains.
- At least one teammate reviews the changes before merge.

## 9. Safety note for forensic data

Git is not an evidence vault. Never commit real case evidence, disk images, memory captures, personal data, credentials or private acquisition records. Production evidence storage, integrity calculations, custody recording, access control, backup and retention must be designed and implemented in the backend—not simulated using browser storage or Git.
