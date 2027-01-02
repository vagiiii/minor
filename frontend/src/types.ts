export interface User {
  id: string;
  investigator_id: string;
  full_name: string;
  role: 'investigator' | 'reviewer' | 'admin' | string;
  permissions: string[];
  is_active: boolean;
  must_change_password: boolean;
  created_at?: string;
  last_login_at?: string | null;
}

export interface CaseItem {
  id: string;
  case_code: string;
  name: string;
  victim_name: string;
  status: string;
  created_by: string | null;
  created_by_name: string | null;
  created_at: string;
  updated_at: string;
  closed_at?: string | null;
  reopened_at?: string | null;
  final_outcome?: string | null;
  evidence_count?: number;
  deleted_evidence_count?: number;
  indicator_count?: number;
  high_indicator_count?: number;
  gps_count?: number;
  correlation_count?: number;
  historical_ref_count?: number;
}

export interface EvidenceMetadataItem {
  id: string;
  category: string;
  field_key: string;
  field_value: string | null;
  extracted_at: string;
}

export interface VerificationRecord {
  id: string;
  evidence_id: string;
  reference_filename: string;
  reference_size_bytes: number;
  reference_sha256: string;
  original_sha256: string;
  exact_match: boolean;
  result_label: string;
  notes?: string | null;
  verified_by?: string | null;
  verified_at: string;
}

export interface GPSLocation {
  id: string;
  case_id: string;
  evidence_id: string;
  evidence_code?: string;
  original_filename?: string;
  file_category?: string;
  latitude: number;
  longitude: number;
  altitude: number | null;
  source_field: string;
  location_origin?: 'EXTRACTED' | 'INFERRED' | 'EXTERNAL' | string;
  captured_at: string | null;
  google_maps_url?: string;
  caveat?: string;
}

export interface AIIndicator {
  id: string;
  case_id: string;
  evidence_id: string | null;
  evidence_code?: string | null;
  evidence_filename?: string | null;
  title: string;
  description: string;
  indicator_type: string;
  priority: 'HIGH' | 'MEDIUM' | 'LOW';
  reason_for_priority: string;
  confidence: number | null;
  classification: 'VERIFIED_FACT' | 'AI_INTERPRETATION' | 'INVESTIGATIVE_HYPOTHESIS';
  analysis_source: string;
  created_at: string;
}

export interface EvidenceItem {
  id: string;
  evidence_code: string;
  case_id: string;
  original_filename: string;
  file_category: string;
  mime_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  processing_status: 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED';
  processing_error?: string | null;
  source_info?: string | null;
  is_deleted?: boolean;
  deleted_at?: string | null;
  deleted_by?: string | null;
  deleted_by_name?: string | null;
  deletion_reason?: string | null;
  uploaded_by?: string | null;
  uploaded_by_name?: string | null;
  uploaded_at: string;
  processed_at?: string | null;
  has_gps: boolean;
  metadata_count: number;
  verification_count: number;
  latest_verification?: VerificationRecord | null;
  metadata?: EvidenceMetadataItem[];
  gps_locations?: GPSLocation[];
  verifications?: VerificationRecord[];
  ai_summary?: {
    analysis_mode: string;
    external_llm_used: boolean;
    summary_text: string;
    caveat: string;
  } | null;
  transcript?: {
    status: string;
    text?: string;
    message?: string;
    segments?: { start: number; end: number; text: string }[];
  } | null;
  extracted_text_preview?: string | null;
  indicators?: AIIndicator[];
  case?: CaseItem;
}

export interface EvidenceCorrelation {
  id: string;
  case_id: string;
  evidence_a_id: string;
  evidence_a_code: string;
  evidence_a_filename: string;
  evidence_b_id: string;
  evidence_b_code: string;
  evidence_b_filename: string;
  correlation_type: string;
  strength: number;
  explanation: string;
  details?: Record<string, unknown>;
  created_at: string;
}

export interface AuditRecord {
  id: number;
  event_id: string;
  investigator_id: string;
  event_type: string;
  case_id: string | null;
  case_code: string | null;
  evidence_id: string | null;
  evidence_code: string | null;
  details: Record<string, unknown>;
  timestamp: string;
  previous_hash: string;
  current_hash: string;
}

export interface AuditVerifyResult {
  valid: boolean;
  records_checked: number;
  broken_at_event_id: string | null;
  reason: string | null;
  head_hash: string;
}

export interface HistoricalCase {
  id: string;
  title: string;
  location: string;
  country: string;
  continent: string;
  incident_category: string;
  latitude: number | null;
  longitude: number | null;
  short_description: string;
  background: string;
  people_entities: string[];
  events: string[];
  timeline: { date: string; event: string }[];
  milestones: { date: string; event: string }[];
  findings: string;
  outcome: string;
  sources: { title: string; url: string; source_type: string; publication_date?: string; retrieved_at?: string }[];
  keywords: string[];
  retrieved_via: string;
  event_date?: string;
  publication_date?: string;
  retrieved_at?: string | null;
  information_type?: string;
  source_quality?: string;
  relevance_score?: number;
}

export interface GraphNode {
  id: string;
  title: string;
  country: string;
  location: string;
  continent: string;
  incident_category: string;
  short_description: string;
  event_date?: string;
  publication_date?: string;
  retrieved_at?: string | null;
  retrieved_via?: string;
  information_type?: string;
  sources?: { title: string; url: string; source_type: string }[];
  latitude: number | null;
  longitude: number | null;
}

export interface CaseHistoricalMatch {
  historical_case: HistoricalCase;
  relevance_score: number;
  similarities: string[];
  differences: string[];
  relevance_explanation: string;
  classification: string;
}

export interface CaseHistoricalReference {
  id: string;
  case_id: string;
  historical_case_id: string;
  historical_case: HistoricalCase | null;
  added_by: string | null;
  added_by_name: string | null;
  relevance_explanation: string;
  similarities: string[];
  differences: string[];
  notes: string;
  classification: string;
  added_at: string;
}

export interface CaseHistoricalIntelResponse {
  inferred_case_category: string;
  inferred_case_country: string;
  extracted_gps_count: number;
  related_cases: CaseHistoricalMatch[];
  saved_references: CaseHistoricalReference[];
  caveat: string;
  discovery_notes?: string[];
  discovered_count?: number;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relationship_type: string;
  weight: number;
  description: string;
}

export interface CaseClosureRecord {
  id: string;
  case_id: string;
  record_type: 'CLOSURE' | 'REOPEN';
  actor_id: string | null;
  actor_name: string | null;
  audit_event_id: string | null;
  suspect_status: string | null;
  suspects: { name: string; details: string }[];
  suspect_notes: string;
  investigative_conclusion: string;
  case_outcome: string;
  outcome_details: string;
  judgment_issued: boolean;
  court_name: string;
  judgment_reference: string;
  judgment_date: string;
  judgment_summary: string;
  judicial_outcome: string;
  judgment_link: string;
  investigation_summary: string;
  main_findings: string;
  supporting_evidence: string[];
  limitations: string;
  final_remarks: string;
  final_report_ref: string;
  reopen_reason: string;
  created_at: string;
}

export interface CaseDashboardResponse {
  case: CaseItem;
  evidence: EvidenceItem[];
  deleted_evidence?: EvidenceItem[];
  indicators: AIIndicator[];
  correlations: EvidenceCorrelation[];
  gps_locations: GPSLocation[];
  historical_references?: CaseHistoricalReference[];
  audit_logs: AuditRecord[];
  closure_history?: CaseClosureRecord[];
  latest_closure?: CaseClosureRecord | null;
}
