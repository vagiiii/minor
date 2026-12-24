import sqlite3

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, token_hash TEXT UNIQUE NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','investigator','reviewer')), created_at TEXT NOT NULL,
  expires_at TEXT, revoked_at TEXT, failed_login_attempts INTEGER NOT NULL DEFAULT 0, locked_until TEXT, is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS cases(
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT UNIQUE, title TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open',
  created_by TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, closed_at TEXT);
CREATE TABLE IF NOT EXISTS case_members(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  case_id TEXT NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
  assigned_by TEXT NOT NULL,
  assigned_at TEXT NOT NULL,
  UNIQUE(case_id, username)
);
CREATE INDEX IF NOT EXISTS ix_case_members_user ON case_members(username, case_id);
CREATE TABLE IF NOT EXISTS evidence(
  id INTEGER PRIMARY KEY AUTOINCREMENT, evidence_id TEXT UNIQUE,
  case_id TEXT NOT NULL REFERENCES cases(case_id), original_name TEXT NOT NULL, stored_name TEXT,
  size INTEGER NOT NULL, sha256 TEXT NOT NULL, md5 TEXT, sha1 TEXT, mime TEXT,
  classification TEXT NOT NULL DEFAULT 'unclassified', status TEXT NOT NULL DEFAULT 'quarantined',
  metadata_json TEXT NOT NULL DEFAULT '{}', added_by TEXT NOT NULL, added_at TEXT NOT NULL,
  last_verified_at TEXT, deleted_at TEXT);
CREATE TABLE IF NOT EXISTS custody_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, evidence_id TEXT, action TEXT NOT NULL,
  actor TEXT NOT NULL, details_json TEXT NOT NULL, ts TEXT NOT NULL,
  prev_hash TEXT NOT NULL, event_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS processing_runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT UNIQUE, evidence_id TEXT NOT NULL,
  profile TEXT NOT NULL, tool_version TEXT NOT NULL, config_json TEXT NOT NULL,
  config_hash TEXT NOT NULL, status TEXT NOT NULL, limitations_json TEXT NOT NULL DEFAULT '[]',
  error TEXT, started_at TEXT NOT NULL, finished_at TEXT, started_by TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS artifacts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, evidence_id TEXT NOT NULL,
  type TEXT NOT NULL, value TEXT NOT NULL, line_no INTEGER, ts TEXT,
  data_json TEXT NOT NULL DEFAULT '{}');
CREATE INDEX IF NOT EXISTS ix_art_ev ON artifacts(evidence_id, type);
CREATE INDEX IF NOT EXISTS ix_art_run ON artifacts(run_id);
CREATE INDEX IF NOT EXISTS ix_cust_case ON custody_events(case_id);
CREATE INDEX IF NOT EXISTS ix_cust_ev ON custody_events(evidence_id);

CREATE TABLE IF NOT EXISTS historical_cases(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  jurisdiction TEXT NOT NULL,
  case_year INTEGER,
  category TEXT NOT NULL,
  procedural_status TEXT NOT NULL,
  summary TEXT NOT NULL,
  narrative TEXT NOT NULL,
  source_refs_json TEXT NOT NULL,
  profile_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  created_by TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_historical_cases_year ON historical_cases(case_year);
CREATE TABLE IF NOT EXISTS case_historical_links(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  case_id TEXT NOT NULL REFERENCES cases(case_id),
  historical_case_id INTEGER NOT NULL REFERENCES historical_cases(id),
  relevance TEXT NOT NULL,
  rationale TEXT NOT NULL,
  linked_by TEXT NOT NULL,
  linked_at TEXT NOT NULL,
  review_status TEXT NOT NULL DEFAULT 'pending',
  reviewed_by TEXT,
  reviewed_at TEXT,
  review_note TEXT NOT NULL DEFAULT '',
  UNIQUE(case_id, historical_case_id)
);
CREATE INDEX IF NOT EXISTS ix_case_historical_links_case ON case_historical_links(case_id);
CREATE TABLE IF NOT EXISTS audit_anchor_receipts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chain_tip TEXT NOT NULL UNIQUE,
  checkpoint_json TEXT NOT NULL,
  receipt_json TEXT NOT NULL,
  anchored_at TEXT NOT NULL,
  anchored_by TEXT NOT NULL
);


CREATE TABLE IF NOT EXISTS findings(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  finding_id TEXT UNIQUE NOT NULL,
  case_id TEXT NOT NULL REFERENCES cases(case_id),
  title TEXT NOT NULL,
  statement TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','submitted','accepted','rejected','needs_revision')),
  confidence TEXT NOT NULL DEFAULT 'undetermined' CHECK(confidence IN ('low','moderate','high','undetermined')),
  limitations_json TEXT NOT NULL DEFAULT '[]',
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS finding_sources(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  finding_id TEXT NOT NULL REFERENCES findings(finding_id),
  evidence_id TEXT NOT NULL REFERENCES evidence(evidence_id),
  artifact_id INTEGER REFERENCES artifacts(id),
  rationale TEXT NOT NULL,
  UNIQUE(finding_id, evidence_id, artifact_id)
);
CREATE TABLE IF NOT EXISTS finding_reviews(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  finding_id TEXT NOT NULL REFERENCES findings(finding_id),
  decision TEXT NOT NULL CHECK(decision IN ('accepted','rejected','needs_revision')),
  reviewer TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  report_id TEXT UNIQUE NOT NULL,
  case_id TEXT NOT NULL REFERENCES cases(case_id),
  title TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','generated')),
  content_json TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_findings_case ON findings(case_id);
CREATE INDEX IF NOT EXISTS ix_reports_case ON reports(case_id);
CREATE TABLE IF NOT EXISTS agent_tasks(
  task_id TEXT PRIMARY KEY,
  case_id TEXT NOT NULL REFERENCES cases(case_id),
  agent_id TEXT NOT NULL,
  objective TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('completed','failed')),
  result_json TEXT NOT NULL,
  limitations_json TEXT NOT NULL DEFAULT '[]',
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_agent_tasks_case ON agent_tasks(case_id, created_at);

CREATE TABLE IF NOT EXISTS processing_jobs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id TEXT UNIQUE NOT NULL,
  evidence_id TEXT NOT NULL REFERENCES evidence(evidence_id),
  profile TEXT NOT NULL,
  options_json TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL CHECK(status IN ('queued','running','completed','failed')),
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  run_id TEXT,
  error TEXT
);
CREATE INDEX IF NOT EXISTS ix_processing_jobs_status_created
  ON processing_jobs(status, created_at);
CREATE INDEX IF NOT EXISTS ix_processing_jobs_evidence
  ON processing_jobs(evidence_id, created_at);

"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DB_PATH"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    with app.app_context():
        db = get_db()
        db.executescript(SCHEMA)
        evidence_columns = {row["name"] for row in db.execute("PRAGMA table_info(evidence)")}
        if "md5" not in evidence_columns:
            db.execute("ALTER TABLE evidence ADD COLUMN md5 TEXT")
        if "sha1" not in evidence_columns:
            db.execute("ALTER TABLE evidence ADD COLUMN sha1 TEXT")
        if "deleted_at" not in evidence_columns:
            db.execute("ALTER TABLE evidence ADD COLUMN deleted_at TEXT")
        case_columns = {row["name"] for row in db.execute("PRAGMA table_info(cases)")}
        if "deleted_at" not in case_columns:
            db.execute("ALTER TABLE cases ADD COLUMN deleted_at TEXT")
        user_columns = {row["name"] for row in db.execute("PRAGMA table_info(users)")}
        if "expires_at" not in user_columns:
            db.execute("ALTER TABLE users ADD COLUMN expires_at TEXT")
        if "revoked_at" not in user_columns:
            db.execute("ALTER TABLE users ADD COLUMN revoked_at TEXT")
        if "password_hash" not in user_columns:
            db.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
        if "failed_login_attempts" not in user_columns:
            db.execute("ALTER TABLE users ADD COLUMN failed_login_attempts INTEGER NOT NULL DEFAULT 0")
        if "locked_until" not in user_columns:
            db.execute("ALTER TABLE users ADD COLUMN locked_until TEXT")
        if "is_active" not in user_columns:
            db.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
        historical_columns = {row["name"] for row in db.execute("PRAGMA table_info(historical_cases)")}
        if "profile_json" not in historical_columns:
            db.execute("ALTER TABLE historical_cases ADD COLUMN profile_json TEXT NOT NULL DEFAULT '{}'")
        link_columns = {row["name"] for row in db.execute("PRAGMA table_info(case_historical_links)")}
        for column, definition in (
            ("reviewed_by", "TEXT"),
            ("reviewed_at", "TEXT"),
            ("review_note", "TEXT NOT NULL DEFAULT ''"),
        ):
            if column not in link_columns:
                db.execute(f"ALTER TABLE case_historical_links ADD COLUMN {column} {definition}")
        # Existing legacy tokens receive a bounded lifetime from their original creation time.
        db.execute(
            "UPDATE users SET expires_at=strftime('%Y-%m-%dT%H:%M:%fZ', created_at, '+12 hours') "
            "WHERE expires_at IS NULL"
        )
        # Backfill access for existing cases without broadening access to all users.
        db.execute(
            """INSERT OR IGNORE INTO case_members(case_id, username, assigned_by, assigned_at)
               SELECT c.case_id, c.created_by, c.created_by, c.created_at
               FROM cases c JOIN users u ON u.username=c.created_by
               WHERE c.case_id IS NOT NULL"""
        )
        db.commit()
        # Seed a small, idempotent, source-cited historical reference catalogue.
        from .historical_seed import seed_historical_cases
        seed_historical_cases(db)
