import uuid
from datetime import datetime, timezone
from .extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


role_permissions = db.Table(
    "role_permissions",
    db.Column("role_id", db.String(36), db.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    db.Column("permission_id", db.String(36), db.ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Role(db.Model):
    __tablename__ = "roles"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    name = db.Column(db.String(64), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255), default="")

    permissions = db.relationship("Permission", secondary=role_permissions, lazy="joined")
    investigators = db.relationship("Investigator", back_populates="role")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "permissions": [p.code for p in self.permissions],
        }


class Permission(db.Model):
    __tablename__ = "permissions"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    code = db.Column(db.String(64), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255), default="")


class Investigator(db.Model):
    __tablename__ = "investigators"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    investigator_id = db.Column(db.String(64), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(128), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role_id = db.Column(db.String(36), db.ForeignKey("roles.id"), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    failed_login_attempts = db.Column(db.Integer, default=0, nullable=False)
    locked_until = db.Column(db.DateTime(timezone=True), nullable=True)
    must_change_password = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)

    role = db.relationship("Role", back_populates="investigators", lazy="joined")

    def has_permission(self, code: str) -> bool:
        if not self.role:
            return False
        if self.role.name == "admin":
            return True
        return any(p.code == code for p in self.role.permissions)

    def to_dict(self):
        return {
            "id": self.id,
            "investigator_id": self.investigator_id,
            "full_name": self.full_name,
            "role": self.role.name if self.role else "investigator",
            "permissions": [p.code for p in self.role.permissions] if self.role else [],
            "is_active": self.is_active,
            "must_change_password": self.must_change_password,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
        }


class UserSession(db.Model):
    __tablename__ = "user_sessions"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    token_hash = db.Column(db.String(64), unique=True, nullable=False, index=True)
    csrf_token = db.Column(db.String(64), nullable=False)
    investigator_pk = db.Column(db.String(36), db.ForeignKey("investigators.id", ondelete="CASCADE"), nullable=False)
    ip_address = db.Column(db.String(64), nullable=True)
    user_agent = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    revoked_at = db.Column(db.DateTime(timezone=True), nullable=True)

    investigator = db.relationship("Investigator", lazy="joined")


class Case(db.Model):
    __tablename__ = "cases"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    case_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    victim_name = db.Column(db.String(200), nullable=False)
    status = db.Column(db.String(32), default="OPEN", nullable=False)
    created_by_id = db.Column(db.String(36), db.ForeignKey("investigators.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    closed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    reopened_at = db.Column(db.DateTime(timezone=True), nullable=True)

    created_by = db.relationship("Investigator", foreign_keys=[created_by_id], lazy="joined")
    assignments = db.relationship("CaseAssignment", back_populates="case", cascade="all, delete-orphan")
    evidence_items = db.relationship("Evidence", back_populates="case", cascade="all, delete-orphan")
    closure_records = db.relationship(
        "CaseClosureRecord",
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="desc(CaseClosureRecord.created_at)",
    )

    def to_dict(self, include_counts: bool = False):
        latest_closure = next((r for r in self.closure_records if r.record_type == "CLOSURE"), None)
        data = {
            "id": self.id,
            "case_code": self.case_code,
            "name": self.name,
            "victim_name": self.victim_name,
            "status": self.status,
            "created_by": self.created_by.investigator_id if self.created_by else None,
            "created_by_name": self.created_by.full_name if self.created_by else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "closed_at": self.closed_at.isoformat() if self.closed_at else None,
            "reopened_at": self.reopened_at.isoformat() if self.reopened_at else None,
            "final_outcome": latest_closure.case_outcome if (self.status == "CLOSED" and latest_closure) else None,
        }
        if include_counts:
            active_ev_ids = [
                row[0] for row in db.session.query(Evidence.id).filter_by(case_id=self.id, is_deleted=False).all()
            ]
            data["evidence_count"] = len(active_ev_ids)
            data["deleted_evidence_count"] = Evidence.query.filter_by(case_id=self.id, is_deleted=True).count()
            data["indicator_count"] = (
                AIIndicator.query.filter(
                    AIIndicator.case_id == self.id,
                    (AIIndicator.evidence_id.is_(None)) | (AIIndicator.evidence_id.in_(active_ev_ids)),
                ).count()
                if active_ev_ids
                else AIIndicator.query.filter(AIIndicator.case_id == self.id, AIIndicator.evidence_id.is_(None)).count()
            )
            data["high_indicator_count"] = (
                AIIndicator.query.filter(
                    AIIndicator.case_id == self.id,
                    AIIndicator.priority == "HIGH",
                    (AIIndicator.evidence_id.is_(None)) | (AIIndicator.evidence_id.in_(active_ev_ids)),
                ).count()
                if active_ev_ids
                else 0
            )
            data["gps_count"] = (
                GPSLocation.query.filter(GPSLocation.case_id == self.id, GPSLocation.evidence_id.in_(active_ev_ids)).count()
                if active_ev_ids
                else 0
            )
            data["correlation_count"] = (
                EvidenceCorrelation.query.filter(
                    EvidenceCorrelation.case_id == self.id,
                    EvidenceCorrelation.evidence_a_id.in_(active_ev_ids),
                    EvidenceCorrelation.evidence_b_id.in_(active_ev_ids),
                ).count()
                if len(active_ev_ids) >= 2
                else 0
            )
            data["historical_ref_count"] = CaseHistoricalReference.query.filter_by(case_id=self.id).count()
        return data


class CaseClosureRecord(db.Model):
    __tablename__ = "case_closure_records"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    case_id = db.Column(db.String(36), db.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    record_type = db.Column(db.String(16), nullable=False, default="CLOSURE")  # CLOSURE | REOPEN
    actor_id = db.Column(db.String(36), db.ForeignKey("investigators.id"), nullable=False)
    audit_event_id = db.Column(db.String(36), nullable=True)

    # Primary suspect
    suspect_status = db.Column(db.String(32), nullable=True)  # identified | multiple | unknown | none_identified
    suspects_json = db.Column(db.JSON, nullable=True)
    suspect_notes = db.Column(db.Text, nullable=True)

    # Investigative conclusion
    investigative_conclusion = db.Column(db.String(64), nullable=True)

    # Case outcome
    case_outcome = db.Column(db.String(128), nullable=True)
    outcome_details = db.Column(db.Text, nullable=True)

    # Judicial information
    judgment_issued = db.Column(db.Boolean, default=False, nullable=False)
    court_name = db.Column(db.String(200), nullable=True)
    judgment_reference = db.Column(db.String(128), nullable=True)
    judgment_date = db.Column(db.String(64), nullable=True)
    judgment_summary = db.Column(db.Text, nullable=True)
    judicial_outcome = db.Column(db.String(200), nullable=True)
    judgment_link = db.Column(db.String(512), nullable=True)

    # Final investigation summary
    investigation_summary = db.Column(db.Text, nullable=True)
    main_findings = db.Column(db.Text, nullable=True)
    supporting_evidence_json = db.Column(db.JSON, nullable=True)
    limitations = db.Column(db.Text, nullable=True)
    final_remarks = db.Column(db.Text, nullable=True)
    final_report_ref = db.Column(db.String(255), nullable=True)

    # Reopen reason (when record_type == 'REOPEN')
    reopen_reason = db.Column(db.Text, nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    case = db.relationship("Case", back_populates="closure_records")
    actor = db.relationship("Investigator", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "case_id": self.case_id,
            "record_type": self.record_type,
            "actor_id": self.actor.investigator_id if self.actor else None,
            "actor_name": self.actor.full_name if self.actor else None,
            "audit_event_id": self.audit_event_id,
            "suspect_status": self.suspect_status,
            "suspects": self.suspects_json or [],
            "suspect_notes": self.suspect_notes or "",
            "investigative_conclusion": self.investigative_conclusion or "",
            "case_outcome": self.case_outcome or "",
            "outcome_details": self.outcome_details or "",
            "judgment_issued": bool(self.judgment_issued),
            "court_name": self.court_name or "",
            "judgment_reference": self.judgment_reference or "",
            "judgment_date": self.judgment_date or "",
            "judgment_summary": self.judgment_summary or "",
            "judicial_outcome": self.judicial_outcome or "",
            "judgment_link": self.judgment_link or "",
            "investigation_summary": self.investigation_summary or "",
            "main_findings": self.main_findings or "",
            "supporting_evidence": self.supporting_evidence_json or [],
            "limitations": self.limitations or "",
            "final_remarks": self.final_remarks or "",
            "final_report_ref": self.final_report_ref or "",
            "reopen_reason": self.reopen_reason or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class CaseAssignment(db.Model):
    __tablename__ = "case_assignments"
    __table_args__ = (
        db.UniqueConstraint("case_id", "investigator_pk", name="uq_case_investigator"),
    )

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    case_id = db.Column(db.String(36), db.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    investigator_pk = db.Column(db.String(36), db.ForeignKey("investigators.id", ondelete="CASCADE"), nullable=False, index=True)
    access_level = db.Column(db.String(32), default="owner", nullable=False)  # owner | collaborator | reviewer
    assigned_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    case = db.relationship("Case", back_populates="assignments")
    investigator = db.relationship("Investigator", lazy="joined")


class Evidence(db.Model):
    __tablename__ = "evidence"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    evidence_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    case_id = db.Column(db.String(36), db.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    uploaded_by_id = db.Column(db.String(36), db.ForeignKey("investigators.id"), nullable=False)

    original_filename = db.Column(db.String(255), nullable=False)
    safe_storage_name = db.Column(db.String(255), nullable=False, unique=True)
    storage_rel_path = db.Column(db.String(512), nullable=False)
    file_category = db.Column(db.String(32), nullable=False)  # image | video | audio | document | other
    mime_type = db.Column(db.String(128), nullable=False)
    file_size_bytes = db.Column(db.BigInteger, nullable=False)
    sha256_hash = db.Column(db.String(64), nullable=False, index=True)

    processing_status = db.Column(db.String(32), default="PENDING", nullable=False)  # PENDING | PROCESSING | COMPLETED | FAILED
    processing_error = db.Column(db.Text, nullable=True)
    source_info = db.Column(db.String(255), nullable=True)
    extracted_text = db.Column(db.Text, nullable=True)
    transcript_json = db.Column(db.JSON, nullable=True)
    ai_summary_json = db.Column(db.JSON, nullable=True)

    is_deleted = db.Column(db.Boolean, default=False, nullable=False, index=True)
    deleted_at = db.Column(db.DateTime(timezone=True), nullable=True)
    deleted_by_id = db.Column(db.String(36), db.ForeignKey("investigators.id"), nullable=True)
    deletion_reason = db.Column(db.Text, nullable=True)

    uploaded_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    processed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    case = db.relationship("Case", back_populates="evidence_items")
    uploaded_by = db.relationship("Investigator", foreign_keys=[uploaded_by_id], lazy="joined")
    deleted_by = db.relationship("Investigator", foreign_keys=[deleted_by_id], lazy="joined")
    metadata_records = db.relationship("EvidenceMetadata", back_populates="evidence", cascade="all, delete-orphan")
    verifications = db.relationship("VerificationRecord", back_populates="evidence", cascade="all, delete-orphan", order_by="desc(VerificationRecord.verified_at)")
    gps_locations = db.relationship("GPSLocation", back_populates="evidence", cascade="all, delete-orphan")
    hashes = db.relationship("EvidenceHash", back_populates="evidence", cascade="all, delete-orphan")

    def to_dict(self, include_details: bool = False):
        data = {
            "id": self.id,
            "evidence_code": self.evidence_code,
            "case_id": self.case_id,
            "original_filename": self.original_filename,
            "file_category": self.file_category,
            "mime_type": self.mime_type,
            "file_size_bytes": self.file_size_bytes,
            "sha256_hash": self.sha256_hash,
            "processing_status": self.processing_status,
            "processing_error": self.processing_error,
            "source_info": self.source_info,
            "is_deleted": bool(self.is_deleted),
            "deleted_at": self.deleted_at.isoformat() if self.deleted_at else None,
            "deleted_by": self.deleted_by.investigator_id if self.deleted_by else None,
            "deleted_by_name": self.deleted_by.full_name if self.deleted_by else None,
            "deletion_reason": self.deletion_reason,
            "uploaded_by": self.uploaded_by.investigator_id if self.uploaded_by else None,
            "uploaded_by_name": self.uploaded_by.full_name if self.uploaded_by else None,
            "uploaded_at": self.uploaded_at.isoformat() if self.uploaded_at else None,
            "processed_at": self.processed_at.isoformat() if self.processed_at else None,
            "has_gps": len(self.gps_locations) > 0,
            "metadata_count": len(self.metadata_records),
            "verification_count": len(self.verifications),
            "latest_verification": self.verifications[0].to_dict() if self.verifications else None,
        }
        if include_details:
            data["metadata"] = [m.to_dict() for m in self.metadata_records]
            data["gps_locations"] = [g.to_dict() for g in self.gps_locations]
            data["verifications"] = [v.to_dict() for v in self.verifications]
            data["ai_summary"] = self.ai_summary_json
            data["transcript"] = self.transcript_json
            data["extracted_text_preview"] = (self.extracted_text[:4000] if self.extracted_text else None)
            data["hashes"] = [h.to_dict() for h in self.hashes]
        return data


class EvidenceHash(db.Model):
    __tablename__ = "evidence_hashes"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    evidence_id = db.Column(db.String(36), db.ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True)
    algorithm = db.Column(db.String(32), default="SHA-256", nullable=False)
    digest = db.Column(db.String(128), nullable=False)
    recorded_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    evidence = db.relationship("Evidence", back_populates="hashes")

    def to_dict(self):
        return {
            "id": self.id,
            "algorithm": self.algorithm,
            "digest": self.digest,
            "recorded_at": self.recorded_at.isoformat() if self.recorded_at else None,
        }


class EvidenceMetadata(db.Model):
    __tablename__ = "evidence_metadata"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    evidence_id = db.Column(db.String(36), db.ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True)
    category = db.Column(db.String(64), nullable=False)  # exif | gps | document | media | system | entities
    field_key = db.Column(db.String(128), nullable=False)
    field_value = db.Column(db.Text, nullable=True)
    extracted_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    evidence = db.relationship("Evidence", back_populates="metadata_records")

    def to_dict(self):
        return {
            "id": self.id,
            "category": self.category,
            "field_key": self.field_key,
            "field_value": self.field_value,
            "extracted_at": self.extracted_at.isoformat() if self.extracted_at else None,
        }


class VerificationRecord(db.Model):
    __tablename__ = "verification_records"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    evidence_id = db.Column(db.String(36), db.ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True)
    case_id = db.Column(db.String(36), db.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    verified_by_id = db.Column(db.String(36), db.ForeignKey("investigators.id"), nullable=False)
    reference_filename = db.Column(db.String(255), nullable=False)
    reference_size_bytes = db.Column(db.BigInteger, nullable=False)
    reference_sha256 = db.Column(db.String(64), nullable=False)
    original_sha256 = db.Column(db.String(64), nullable=False)
    exact_match = db.Column(db.Boolean, nullable=False)
    notes = db.Column(db.Text, nullable=True)
    verified_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    evidence = db.relationship("Evidence", back_populates="verifications")
    verified_by = db.relationship("Investigator", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "evidence_id": self.evidence_id,
            "reference_filename": self.reference_filename,
            "reference_size_bytes": self.reference_size_bytes,
            "reference_sha256": self.reference_sha256,
            "original_sha256": self.original_sha256,
            "exact_match": self.exact_match,
            "result_label": "Exact hash match" if self.exact_match else "No exact hash match",
            "notes": self.notes,
            "verified_by": self.verified_by.investigator_id if self.verified_by else None,
            "verified_at": self.verified_at.isoformat() if self.verified_at else None,
        }


class GPSLocation(db.Model):
    __tablename__ = "gps_locations"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    case_id = db.Column(db.String(36), db.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_id = db.Column(db.String(36), db.ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, index=True)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    altitude = db.Column(db.Float, nullable=True)
    source_field = db.Column(db.String(64), default="EXIF GPS", nullable=False)
    location_origin = db.Column(db.String(32), default="EXTRACTED", nullable=False)  # EXTRACTED | INFERRED | EXTERNAL
    captured_at = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    evidence = db.relationship("Evidence", back_populates="gps_locations", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "case_id": self.case_id,
            "evidence_id": self.evidence_id,
            "evidence_code": self.evidence.evidence_code if self.evidence else None,
            "original_filename": self.evidence.original_filename if self.evidence else None,
            "file_category": self.evidence.file_category if self.evidence else None,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "altitude": self.altitude,
            "source_field": self.source_field,
            "location_origin": self.location_origin or "EXTRACTED",
            "captured_at": self.captured_at,
            "google_maps_url": f"https://www.google.com/maps?q={self.latitude},{self.longitude}",
            "caveat": "Embedded GPS metadata does not by itself establish where an incident occurred.",
        }


class AIIndicator(db.Model):
    __tablename__ = "ai_indicators"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    case_id = db.Column(db.String(36), db.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_id = db.Column(db.String(36), db.ForeignKey("evidence.id", ondelete="CASCADE"), nullable=True, index=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False)
    indicator_type = db.Column(db.String(64), nullable=False)  # timestamp | gps | metadata | entity | consistency | relationship | observation
    priority = db.Column(db.String(16), nullable=False)  # HIGH | MEDIUM | LOW
    reason_for_priority = db.Column(db.Text, nullable=False)
    confidence = db.Column(db.Float, nullable=True)
    classification = db.Column(db.String(32), nullable=False)  # VERIFIED_FACT | AI_INTERPRETATION | INVESTIGATIVE_HYPOTHESIS
    analysis_source = db.Column(db.String(64), default="local_metadata_analyzer", nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    evidence = db.relationship("Evidence", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "case_id": self.case_id,
            "evidence_id": self.evidence_id,
            "evidence_code": self.evidence.evidence_code if self.evidence else None,
            "evidence_filename": self.evidence.original_filename if self.evidence else None,
            "title": self.title,
            "description": self.description,
            "indicator_type": self.indicator_type,
            "priority": self.priority,
            "reason_for_priority": self.reason_for_priority,
            "confidence": self.confidence,
            "classification": self.classification,
            "analysis_source": self.analysis_source,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class EvidenceCorrelation(db.Model):
    __tablename__ = "evidence_correlations"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    case_id = db.Column(db.String(36), db.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    evidence_a_id = db.Column(db.String(36), db.ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False)
    evidence_b_id = db.Column(db.String(36), db.ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False)
    correlation_type = db.Column(db.String(64), nullable=False)  # gps_proximity | temporal | shared_metadata | shared_entity | content_similarity | exact_hash
    strength = db.Column(db.Float, nullable=False)  # 0.0 to 1.0
    explanation = db.Column(db.Text, nullable=False)
    details_json = db.Column(db.JSON, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    evidence_a = db.relationship("Evidence", foreign_keys=[evidence_a_id], lazy="joined")
    evidence_b = db.relationship("Evidence", foreign_keys=[evidence_b_id], lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "case_id": self.case_id,
            "evidence_a_id": self.evidence_a_id,
            "evidence_a_code": self.evidence_a.evidence_code if self.evidence_a else None,
            "evidence_a_filename": self.evidence_a.original_filename if self.evidence_a else None,
            "evidence_b_id": self.evidence_b_id,
            "evidence_b_code": self.evidence_b.evidence_code if self.evidence_b else None,
            "evidence_b_filename": self.evidence_b.original_filename if self.evidence_b else None,
            "correlation_type": self.correlation_type,
            "strength": round(self.strength, 3),
            "explanation": self.explanation,
            "details": self.details_json,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AuditRecord(db.Model):
    __tablename__ = "audit_records"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    event_id = db.Column(db.String(36), unique=True, nullable=False, default=new_uuid)
    investigator_id_str = db.Column(db.String(64), nullable=True, index=True)
    event_type = db.Column(db.String(64), nullable=False, index=True)
    case_id = db.Column(db.String(36), db.ForeignKey("cases.id", ondelete="SET NULL"), nullable=True, index=True)
    case_code = db.Column(db.String(32), nullable=True)
    evidence_id = db.Column(db.String(36), nullable=True)
    evidence_code = db.Column(db.String(32), nullable=True)
    details_json = db.Column(db.JSON, nullable=False, default=dict)
    ip_address = db.Column(db.String(64), nullable=True)
    timestamp = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    previous_hash = db.Column(db.String(64), nullable=False)
    current_hash = db.Column(db.String(64), nullable=False, unique=True)

    def to_dict(self):
        return {
            "id": self.id,
            "event_id": self.event_id,
            "investigator_id": self.investigator_id_str or "SYSTEM",
            "event_type": self.event_type,
            "case_id": self.case_id,
            "case_code": self.case_code,
            "evidence_id": self.evidence_id,
            "evidence_code": self.evidence_code,
            "details": self.details_json,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "previous_hash": self.previous_hash,
            "current_hash": self.current_hash,
        }


class HistoricalCase(db.Model):
    __tablename__ = "historical_cases"

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    external_source_id = db.Column(db.String(255), unique=True, nullable=True, index=True)
    title = db.Column(db.String(300), nullable=False, index=True)
    location = db.Column(db.String(200), nullable=True)
    country = db.Column(db.String(100), nullable=True, index=True)
    continent = db.Column(db.String(64), nullable=True, index=True)
    incident_category = db.Column(db.String(100), nullable=True, index=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    short_description = db.Column(db.Text, nullable=True)
    background = db.Column(db.Text, nullable=True)
    people_entities_json = db.Column(db.JSON, nullable=True)
    events_json = db.Column(db.JSON, nullable=True)
    timeline_json = db.Column(db.JSON, nullable=True)
    milestones_json = db.Column(db.JSON, nullable=True)
    findings = db.Column(db.Text, nullable=True)
    outcome = db.Column(db.Text, nullable=True)
    sources_json = db.Column(db.JSON, nullable=True)
    keywords_json = db.Column(db.JSON, nullable=True)
    embedding_json = db.Column(db.JSON, nullable=True)
    retrieved_via = db.Column(db.String(64), default="wikipedia_api", nullable=False)
    event_date = db.Column(db.String(64), nullable=True)
    publication_date = db.Column(db.String(64), nullable=True)
    retrieved_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=True)
    information_type = db.Column(db.String(32), default="SOURCED_PUBLIC", nullable=False)  # SOURCED_PUBLIC | REPORTED_CLAIM | AI_ASSESSMENT
    source_quality = db.Column(db.String(32), default="SECONDARY", nullable=False)  # PRIMARY | SECONDARY | NEWS
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self, include_embedding: bool = False):
        data = {
            "id": self.id,
            "external_source_id": self.external_source_id,
            "title": self.title,
            "location": self.location or "",
            "country": self.country or "Unspecified",
            "continent": self.continent or "Unspecified",
            "incident_category": self.incident_category or "Historical Investigation",
            "latitude": self.latitude,
            "longitude": self.longitude,
            "short_description": self.short_description or "",
            "background": self.background or "",
            "people_entities": self.people_entities_json or [],
            "events": self.events_json or [],
            "timeline": self.timeline_json or [],
            "milestones": self.milestones_json or [],
            "findings": self.findings or "",
            "outcome": self.outcome or "",
            "sources": self.sources_json or [],
            "keywords": self.keywords_json or [],
            "retrieved_via": self.retrieved_via,
            "event_date": self.event_date or "",
            "publication_date": self.publication_date or "",
            "retrieved_at": (self.retrieved_at or self.created_at).isoformat() if (self.retrieved_at or self.created_at) else None,
            "information_type": self.information_type or "SOURCED_PUBLIC",
            "source_quality": self.source_quality or "SECONDARY",
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_embedding:
            data["embedding"] = self.embedding_json
        return data


class CaseHistoricalReference(db.Model):
    __tablename__ = "case_historical_references"
    __table_args__ = (
        db.UniqueConstraint("case_id", "historical_case_id", name="uq_case_hist_ref"),
    )

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    case_id = db.Column(db.String(36), db.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    historical_case_id = db.Column(db.String(36), db.ForeignKey("historical_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    added_by_id = db.Column(db.String(36), db.ForeignKey("investigators.id"), nullable=False)
    relevance_explanation = db.Column(db.Text, nullable=True)
    similarities_json = db.Column(db.JSON, nullable=True)
    differences_json = db.Column(db.JSON, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    classification = db.Column(db.String(32), default="AI_OBSERVATION", nullable=False)  # HISTORICAL_FACT | REPORTED_CLAIM | AI_OBSERVATION | INVESTIGATIVE_HYPOTHESIS
    added_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    historical_case = db.relationship("HistoricalCase", lazy="joined")
    added_by = db.relationship("Investigator", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "case_id": self.case_id,
            "historical_case_id": self.historical_case_id,
            "historical_case": self.historical_case.to_dict() if self.historical_case else None,
            "added_by": self.added_by.investigator_id if self.added_by else None,
            "added_by_name": self.added_by.full_name if self.added_by else None,
            "relevance_explanation": self.relevance_explanation or "",
            "similarities": self.similarities_json or [],
            "differences": self.differences_json or [],
            "notes": self.notes or "",
            "classification": self.classification or "AI_OBSERVATION",
            "added_at": self.added_at.isoformat() if self.added_at else None,
        }


class KnowledgeGraphEdge(db.Model):
    __tablename__ = "knowledge_graph_edges"
    __table_args__ = (
        db.UniqueConstraint("source_case_id", "target_case_id", "relationship_type", name="uq_kg_edge"),
    )

    id = db.Column(db.String(36), primary_key=True, default=new_uuid)
    source_case_id = db.Column(db.String(36), db.ForeignKey("historical_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    target_case_id = db.Column(db.String(36), db.ForeignKey("historical_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    relationship_type = db.Column(db.String(64), nullable=False)  # geographical | category | shared_entity | investigative_pattern | semantic_similarity
    weight = db.Column(db.Float, default=0.5, nullable=False)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "source": self.source_case_id,
            "target": self.target_case_id,
            "relationship_type": self.relationship_type,
            "weight": round(self.weight, 3),
            "description": self.description or "",
        }
