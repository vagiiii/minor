# TRACE-DF teacher demonstration guide

This guide prepares the current development branch for a controlled academic prototype demonstration. It uses synthetic training evidence only. It is not a production deployment or a forensic validation certificate.

## Demonstration acceptance criteria

Before presenting, confirm that you can:

1. Sign in through the authenticated Flask API.
2. Create an investigation case and open its workspace.
3. Upload a small synthetic evidence file and see its SHA-256 digest.
4. Verify the stored evidence digest and inspect the custody history.
5. Run the supported processing profile and inspect extracted artifacts.
6. Review the timeline and exact-match graph where supported data exists.
7. Run a deterministic investigator-assist task and inspect its source references and limitations.
8. Create a finding linked to its source evidence, submit it for review, and record a reviewer decision.
9. Generate an unsigned report snapshot and export it.

Do not describe unsupported disk recovery, memory forensics, packet reassembly, or autonomous AI as implemented capabilities.

## 1. Start the backend (Windows PowerShell)

First, open PowerShell in the folder where you keep your projects. If you already have the repository locally, update it with:

```powershell
cd .\minor
git fetch origin
git switch work/trace-df-auth-and-ux
git pull --ff-only origin work/trace-df-auth-and-ux
cd ..
```

If you do not have a local clone, use this instead:

```powershell
git clone --branch work/trace-df-auth-and-ux https://github.com/vagiiii/minor.git minor
```

Continue from the **parent folder that contains the `minor` repository folder**:
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r .\minor\requirements.txt
$env:TRACEDF_DATA = "$PWD\minor\data"
$env:TRACEDF_CORS_ORIGIN = "http://127.0.0.1:5173"
flask --app minor:create_app run --host 127.0.0.1 --port 5000
```

Keep this terminal open. Check `http://127.0.0.1:5000/api/health`; it should return `{"status":"ok"}`.

## 2. Create demonstration accounts

In a second PowerShell terminal opened in the same repository-parent folder, activate the same virtual environment and run:

```powershell
flask --app minor:create_app create-user demo-admin admin
flask --app minor:create_app set-password demo-admin
flask --app minor:create_app create-user demo-investigator investigator
flask --app minor:create_app set-password demo-investigator
flask --app minor:create_app create-user demo-reviewer reviewer
flask --app minor:create_app set-password demo-reviewer
```

Use unique passwords of at least 12 characters. The password prompt is hidden. Run `create-user` only the first time; if a demo account already exists, run only its `set-password` command. Do not put passwords, API tokens, or the local `data/` directory in Git or presentation screenshots.

## 3. Start the processing worker

The connected frontend queues processing jobs. A separate worker must be running for those jobs to complete. Open a third PowerShell terminal in the same repository-parent folder and run:

```powershell
.\\.venv\\Scripts\\Activate.ps1
$env:TRACEDF_DATA = "$PWD\\minor\\data"
$env:TRACEDF_CORS_ORIGIN = "http://127.0.0.1:5173"
flask --app minor:create_app worker
```

Keep this terminal open while demonstrating evidence processing.

## 4. Start the frontend

In a third terminal:

```powershell
cd .\minor\frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`. Choose the investigator sign-in mode and use the demo investigator credentials.

## 4. Create a synthetic evidence fixture

Create a harmless text file outside the repository's source folders:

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

The IP ranges above are reserved for documentation and examples. This fixture is not real incident evidence.

## 5. Suggested teacher demonstration sequence

1. Sign in as `demo-investigator` in connected API mode.
2. Create a case named **Synthetic Endpoint Investigation**.
3. Open the case and register the fixture created above as evidence.
4. Show the recorded SHA-256 digest, then run integrity verification.
5. Open custody history and explain that TRACE-DF records a hash-linked application custody log; it is not a digital signature or proof of admissibility.
6. Run the supported forensic processing profile. Show extracted indicators and timestamped events, including parser limitations.
7. Open the timeline and intelligence graph. Explain that the graph shows supported exact-match relationships only; a match is a lead, not attribution.
8. Run an investigator-assist task. Explain that the current workflows are deterministic and read-only; they do not autonomously approve findings.
9. Prepare a source-linked finding draft. Keep its confidence and limitations explicit.
10. Use the administrator account to assign `demo-reviewer` to the case. Sign out, sign in as `demo-reviewer`, and record a review decision if the review controls are available to that role.
11. Generate an unsigned report snapshot and demonstrate the available exports.

If a module reports that a feature is unsupported or there is no data, explain the limitation rather than substituting fabricated results.

## 6. Pre-presentation checks

From the repository parent folder, with the virtual environment active:

```powershell
python -m pytest -q
```

Then run the frontend checks:

```powershell
cd .\minor\frontend
npm ci
npm run typecheck
npm run build
npx playwright install chromium
npm run test:e2e
```

The browser suite is also run automatically once for each pull-request update. Check the latest [PR #4 checks](https://github.com/vagiiii/minor/pull/4) rather than starting another run manually. A green CI browser run validates the Playwright test scenarios; it does not replace starting the local application and demonstrating the live backend workflow.

## Prototype boundary

This is an academic development prototype. Use synthetic or explicitly authorized material only. The current branch does not provide full filesystem traversal/recovery, Volatility 3 memory analysis, EWF support, general PCAP payload decoding or TCP stream reconstruction, autonomous agent tool orchestration, parser sandboxing, production key management, or a formal security review. The report exports are unsigned drafts and do not certify findings or admissibility.
