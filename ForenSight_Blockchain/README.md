# ForenSight Blockchain Integrity Module

A standalone, permissioned, application-managed tamper-evident evidence integrity and verification service for **ForenSight**, built with **FastAPI**, **SQLAlchemy**, **Pydantic**, and **cryptography** (Ed25519 + SHA-256).

## Quick Start

```bash
# Python 3.14 is required
# Windows PowerShell:
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python run.py

# macOS / Linux:
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python run.py
```

Open Swagger UI at `http://127.0.0.1:8000/docs`.

## Running Tests

```bash
pytest -v
```
