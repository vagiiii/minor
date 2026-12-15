import io
from app.config.settings import settings
from app.database.database import SessionLocal
from app.database.init_db import init_db
from app.security.key_management import generate_ed25519_keypair
from app.services.custody_service import record_custody_event
from app.services.evidence_service import register_evidence_file
from app.services.manifest_service import build_and_store_case_manifest
from app.services.merkle_service import create_merkle_batch
from app.services.report_service import register_report_version
from fastapi import UploadFile

if __name__ == "__main__":
    init_db()
    generate_ed25519_keypair(settings.SIGNING_PRIVATE_KEY_PATH, settings.SIGNING_PUBLIC_KEY_PATH)
    db = SessionLocal()
    try:
        with db.begin():
            sample_bytes = b"FORENSIGHT-SYNTHETIC-EVIDENCE-SAMPLE-001"
            upload = UploadFile(filename="synthetic_sample_001.bin", file=io.BytesIO(sample_bytes))
            ev = register_evidence_file(
                db,
                case_id="CASE-DEMO-2026",
                title="Synthetic Disk Image 001",
                description="Non-sensitive synthetic test fixture for demonstration.",
                upload_file=upload,
                actor_id="actor-examiner-01",
            )
            evt1 = record_custody_event(
                db,
                evidence_id=ev.evidence_id,
                event_type="REGISTRATION",
                actor_id="actor-examiner-01",
                notes="Initial synthetic evidence registration",
                idempotency_key="demo-idem-001",
            )
            evt2 = record_custody_event(
                db,
                evidence_id=ev.evidence_id,
                event_type="EXAMINATION",
                actor_id="actor-examiner-01",
                notes="Read-only hash examination",
                idempotency_key="demo-idem-002",
            )
            batch = create_merkle_batch(db, event_ids=[evt1.event_id, evt2.event_id], commit_block=True)
            register_report_version(
                db,
                report_id="RPT-DEMO-001",
                case_id="CASE-DEMO-2026",
                report_sha256=ev.sha256_hash,
                investigator_id="actor-examiner-01",
            )
            manifest = build_and_store_case_manifest(db, "CASE-DEMO-2026")
        print(f"Created demo evidence {ev.evidence_id}, batch {batch.batch_id}, manifest {manifest.manifest_hash}")
    finally:
        db.close()
