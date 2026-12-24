# TRACE-DF local development guide

This guide is for the **development branch** `work/trace-df-auth-and-ux`. It is not a deployment guide. Keep investigation data synthetic or explicitly authorized until the security review is complete.

## Prerequisites

- Git
- Python 3.11 or newer
- Node.js 22.12 or newer (Vite 8 requirement)
- npm (bundled with Node)
- Windows PowerShell, macOS Terminal or Linux shell

## 1. Get the working branch

```bash
git clone https://github.com/vagiiii/minor.git
cd minor
git fetch origin
git switch work/trace-df-auth-and-ux
git pull --ff-only origin work/trace-df-auth-and-ux
```

If the repository is already cloned, do not reclone it. Switch to the branch and pull only if you have no uncommitted work. Commit or safely stash local work first.

## 2. Create the Python environment

### Windows PowerShell

Run from the repository parent directory (the directory containing the `minor` package):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
$env:TRACEDF_DATA = "$PWD\data"
$env:TRACEDF_CORS_ORIGIN = "http://127.0.0.1:5173"
flask --app minor:create_app run --host 127.0.0.1 --port 5000
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
export TRACEDF_DATA="$PWD/data"
export TRACEDF_CORS_ORIGIN="http://127.0.0.1:5173"
flask --app minor:create_app run --host 127.0.0.1 --port 5000
```

Keep this terminal running. Verify the API at `http://127.0.0.1:5000/api/health`; expected response: `{"status":"ok"}`.

## 3. Provision a development investigator

Open a second terminal in the repository parent directory and activate the same virtual environment.

```bash
flask --app minor:create_app create-user investigator investigator
flask --app minor:create_app set-password investigator
```

The first command creates a development account with the investigator role. The second prompts for a password (minimum 12 characters). Do not put passwords or tokens in source files, screenshots or chat. Create a separate reviewer account with role `reviewer` when testing the review workflow.

If an account already exists, use the password command to set its password; do not repeatedly create duplicate usernames.

## 4. Start the React frontend

In another terminal:

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173`. Select investigator sign-in and use the account created above. The frontend talks to the Flask API at `http://localhost:5000`.

## 5. Validate changes

Backend tests (repository parent):

```bash
python -m pytest -q
```

Frontend type-check and production bundle:

```bash
cd frontend
npm run build
```

Browser tests (requires Playwright Chromium):

```bash
npx playwright install --with-deps chromium
npm run test:e2e
```

GitHub Actions runs the backend tests, frontend type-check/build, Playwright browser tests and documentation checks on pushes to this branch and pull requests. Review the latest run before considering a change validated.

## 6. Persistent processing worker

Processing can be submitted asynchronously without holding an HTTP request open.

Start the API in one terminal, then start the worker in a second terminal from the repository parent:

```bash
flask --app minor:create_app worker --poll-seconds 2
```

Submit a job with an authenticated investigator/admin token:

```http
POST /api/processing/enqueue
Content-Type: application/json
Authorization: Bearer <token>

{"evidence_id":"<evidence-id>","profile":"full"}
```

The API returns HTTP 202 and a `job_id`. Poll `GET /api/processing/jobs/<job_id>` for `queued`, `running`, `completed` or `failed`. A completed job includes its `run_id`; retrieve its artifacts using `GET /api/artifacts?run_id=<run-id>`.

The worker re-hashes the acquired evidence before parsing, writes the usual processing run/artifacts and custody events, and requeues interrupted `running` jobs when it starts. The API and worker must share the same persistent `TRACEDF_DATA` volume. The Compose deployment defines separate API and worker services sharing that volume. Run one worker instance with this SQLite queue; it is not a distributed multi-worker scheduler.

The original synchronous `POST /api/processing` endpoint remains available for compatibility and automated tests.

## 7. Development data and evidence handling

- Local database and uploaded files are written beneath `TRACEDF_DATA` (default: `data/`).
- Keep `data/`, secrets, access tokens and original evidence out of Git.
- Use synthetic or explicitly authorized sample material only.
- Never alter original evidence in place. Work on verified copies and preserve acquisition hashes and provenance.
- The existing parser supports bounded UTF-8 text/indicator/timestamp extraction and a limited classic-PCAP Ethernet IPv4/IPv6 header and TCP/UDP port workflow. Unsupported files must be reported as unsupported, not silently treated as parsed.
- Historical matches are contextual leads, not case evidence. An investigator must review and explicitly link any relevant source.
- AI-generated content must be marked as machine-assisted, source-linked and pending human review. No autonomous approval of findings.

## Current development boundary

This branch is a working academic development build, not a production forensic deployment. Disk support currently validates MBR/GPT partition tables and reads bounded NTFS/FAT/exFAT/ext boot/superblock geometry only; it does not traverse directories or recover files. PCAPNG support currently decodes bounded Ethernet Enhanced Packet Blocks only, without stream reassembly or payload decoding. Memory analysis (Volatility 3), EWF, full LLM tool orchestration, large-scale verified historical-source ingestion, background processing, parser isolation and production security controls still require implementation and validation. Do not use live sensitive evidence or deploy this build before the project security review.


## Report export validation

Authenticated report snapshots can be exported as Markdown, JSON, PDF and DOCX. The export routes require the same bearer token and case membership checks as report reads. Every format is explicitly an unsigned draft; it does not certify findings or establish admissibility. The PDF and DOCX renderers use ReportLab and python-docx, installed from `requirements.txt`.
