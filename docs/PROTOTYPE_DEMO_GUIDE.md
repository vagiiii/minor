# TRACE-DF teacher demonstration guide

Use this guide to run the connected academic prototype on Windows. Use synthetic training data only. This is not a production deployment or a forensic validation certificate.

## What the demonstration should prove

1. Investigator password sign-in against the Flask API.
2. Creating a case in the server database.
3. Uploading a harmless synthetic text file and receiving its SHA-256 digest.
4. Re-verifying the stored file and inspecting the custody history.
5. Processing the evidence and reviewing extracted artifacts.
6. Reviewing the timeline and exact-match graph when the file contains supported data.
7. Running a deterministic investigator-assist task.
8. Preparing a source-linked finding, recording a reviewer decision, and generating an unsigned report export.

Do not describe unsupported disk recovery, memory forensics, packet reassembly, or autonomous AI as implemented capabilities.

## 1. Get the development branch

Open PowerShell in the folder where you keep your projects.

If you already have the `minor` repository locally:

```powershell
cd .\minor
git fetch origin
git switch work/trace-df-auth-and-ux
git pull --ff-only origin work/trace-df-auth-and-ux
cd ..
```

If you do not have a local clone:

```powershell
git clone --branch work/trace-df-auth-and-ux https://github.com/vagiiii/minor.git minor
```

The commands below assume your current directory is the **parent folder containing the `minor` repository folder**. The Python virtual environment will be stored in this parent folder; the application data and SQLite database will be stored in `minor\data`.

## 2. Install Python dependencies and start the API

In PowerShell, from the repository-parent folder:

```powershell
py -3.11 --version
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r .\minor\requirements-dev.txt
$env:TRACEDF_DATA = "$PWD\minor\data"
$env:TRACEDF_CORS_ORIGIN = "http://127.0.0.1:5173"
flask --app minor:create_app run --host 127.0.0.1 --port 5000
```

Keep this terminal open. Open `http://127.0.0.1:5000/api/health`; the response should be `{"status":"ok"}`.

If PowerShell blocks virtual-environment activation, run this once in that terminal and activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 3. Create the demonstration accounts

Open a **second** PowerShell terminal in the same repository-parent folder. Run:

```powershell
.\.venv\Scripts\Activate.ps1
$env:TRACEDF_DATA = "$PWD\minor\data"
$env:TRACEDF_CORS_ORIGIN = "http://127.0.0.1:5173"

flask --app minor:create_app create-user demo-admin admin
flask --app minor:create_app set-password demo-admin

flask --app minor:create_app create-user demo-investigator investigator
flask --app minor:create_app set-password demo-investigator

flask --app minor:create_app create-user demo-reviewer reviewer
flask --app minor:create_app set-password demo-reviewer
```

Use unique passwords of at least 12 characters. The password prompt is hidden. `create-user` is for first-time account creation; if an account already exists in this database, skip its `create-user` command and run only `set-password`.

**Important:** Keep `TRACEDF_DATA` set exactly as shown in this terminal. This ensures these accounts are created in the same SQLite database used by the API and worker. Do not put passwords, API tokens, or the `minor\data` directory in Git or screenshots.

## 4. Start the background processing worker

The connected frontend submits processing jobs to a queue. A separate worker must be running to execute those jobs.

Open a **third** PowerShell terminal in the same repository-parent folder:

```powershell
.\.venv\Scripts\Activate.ps1
$env:TRACEDF_DATA = "$PWD\minor\data"
$env:TRACEDF_CORS_ORIGIN = "http://127.0.0.1:5173"
flask --app minor:create_app worker
```

Keep this terminal open during the demonstration. If this worker is not running, queued processing jobs will not complete.

## 5. Start the frontend

Open a **fourth** PowerShell terminal:

```powershell
cd .\minor\frontend
$env:VITE_TRACE_DF_API_URL = "http://127.0.0.1:5000"
npm install --no-audit --no-fund
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`. Select **Investigator sign in**, then sign in as `demo-investigator` with the password you set. The frontend uses `http://localhost:5000` as its default API URL; the Flask CORS origin is configured for the frontend address above.

## 6. Create a harmless synthetic evidence file

In any PowerShell terminal:

```powershell
@'
TRACE-DF SYNTHETIC TRAINING FIXTURE
This file contains fictional indicators for an academic demonstration.
Observed source address: 198.51.100.25
Observed destination address: 203.0.113.40
Event timestamp: 2026-12-15T09:30:00Z
User: demo-user
Action: synthetic-login
'@ | Set-Content -Encoding utf8 "$env:TEMP\tracedf-demo-evidence.txt"
```

The IP ranges shown are reserved for documentation and examples. This fixture is not real incident evidence.

## 7. Demonstration sequence

1. Sign in as `demo-investigator` using **Investigator sign in**, not Demo workspace.
2. Open Cases and create a case named **Synthetic Endpoint Investigation**.
3. Open the new case workspace and register the fixture from `%TEMP%\tracedf-demo-evidence.txt` as evidence.
4. Show the server-returned SHA-256 digest. Run integrity verification.
5. Open Chain of custody. Explain that TRACE-DF records a hash-linked application custody log; it is not a digital signature or proof of admissibility.
6. Open Forensic analysis and run the supported processing profile. Wait for the worker to complete the queued job. Inspect the artifacts and their source details.
7. Open Timeline and Intelligence graph. The graph shows supported exact-match relationships only; a match is a lead, not proof of attribution. A small text fixture may not produce graph edges.
8. Open AI operations and run a deterministic investigator-assist task. Explain that these tasks are read-only and do not autonomously approve findings.
9. Prepare a source-linked finding draft. Verify its source evidence and limitations before saving.
10. For reviewer demonstration, assign `demo-reviewer` to the case using the admin account and the case-members controls. Sign in as `demo-reviewer` and record a review decision if the review controls are available for the assigned role.
11. Generate an unsigned report snapshot and demonstrate the available exports.
12. If demonstrating administrative controls, sign in as `demo-admin`. In Cases, use the **Withdraw case** (×) action and confirm the warning. The case disappears from active workspaces; its evidence, reports and custody history remain stored for audit. This is a soft withdrawal, not physical erasure.
13. To demonstrate evidence withdrawal, open an evidence item as an investigator or administrator and choose **Delete evidence**. Confirm the warning. The item is removed from active evidence lists and cannot be processed again; its original quarantined bytes, fingerprints and custody history are retained.

If a module reports that a feature is unsupported or there is no data, explain the limitation rather than fabricating results.

## 8. Local validation commands

From the repository-parent folder, with the virtual environment active and `TRACEDF_DATA` set to `"$PWD\minor\data"`:

```powershell
python -m pytest -q
```

Then:

```powershell
cd .\minor\frontend
npm install --no-audit --no-fund
npm run typecheck
npm run build
npx playwright install chromium
npm run test:e2e
```

The pull request automatically runs these browser tests in GitHub Actions. You do not need to start another GitHub run manually. Check the latest [PR #4 checks](https://github.com/vagiiii/minor/pull/4). A green browser-test run validates the Playwright scenarios; it does not replace starting the local app and completing the live workflow above.

## Prototype boundary

This is an academic development prototype. Use synthetic or explicitly authorized material only. The current branch does not provide full filesystem traversal/recovery, Volatility 3 memory analysis, EWF support, general PCAP payload decoding or TCP stream reconstruction, autonomous agent tool orchestration, parser sandboxing, production key management, or a formal security review. Report exports are unsigned drafts and do not certify findings or admissibility.
