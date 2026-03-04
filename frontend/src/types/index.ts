/**
 * TypeScript type definitions for ARIA application.
 * Mirrors the backend Pydantic schemas.
 */

// ── Enums ──────────────────────────────────────────────────────────────────

export type ClaimStatus =
  | "DRAFT"
  | "PENDING_REVIEW"
  | "APPROVED"
  | "SUBMITTED"
  | "ACKNOWLEDGED"
  | "PAID"
  | "PARTIAL_PAID"
  | "DENIED"
  | "APPEALING"
  | "APPEAL_APPROVED"
  | "VOIDED";

export type IngestionMode = "fhir" | "file_upload" | "api";
export type EHRType = "homecare_homebase" | "matrixcare" | "alora" | "kinnser" | "other";
export type Clearinghouse = "waystar" | "changehealthcare";
export type RiskLevel = "low" | "medium" | "high" | "critical";
export type ClaimPriority = "urgent" | "high" | "normal" | "low";

// ── Code Types ─────────────────────────────────────────────────────────────

export interface ICD10Code {
  code: string;
  description: string;
  confidence: number;
  is_primary: boolean;
  supporting_text?: string;
  source_document_id?: string;
}

export interface CPTCode {
  code: string;
  description: string;
  confidence: number;
  units: number;
  modifier?: string;
  supporting_text?: string;
  source_document_id?: string;
}

export interface HCPCSCode {
  code: string;
  description: string;
  confidence: number;
  quantity?: number;
  supporting_text?: string;
  source_document_id?: string;
}

export interface DenialRiskReason {
  reason: string;
  severity: RiskLevel;
  suggested_fix?: string;
  category?: string;
}

export interface PDGMInfo {
  hipps_code?: string;
  clinical_group?: string;
  functional_level?: string;
  comorbidity_adj?: string;
  episode_payment_amount?: number;
}

export interface Agency {
  id: string;
  name: string;
  npi: string;
  fhir_url?: string;
  ingestion_mode: IngestionMode;
  billing_rate?: number;
  active: boolean;
  contact_name?: string;
  contact_email?: string;
  ehr_type?: EHRType;
  clearinghouse: Clearinghouse;
  created_at: string;
  updated_at: string;
}

export interface Patient {
  id: string;
  agency_id: string;
  fhir_patient_id?: string;
  mrn?: string;
  first_name: string;
  last_name: string;
  dob?: string;
  gender?: string;
  mbi?: string;
  insurance_info?: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface Claim {
  id: string;
  patient_id: string;
  agency_id: string;
  status: ClaimStatus;
  episode_start_date?: string;
  episode_end_date?: string;
  icd10_codes?: ICD10Code[];
  cpt_codes?: CPTCode[];
  hcpcs_codes?: HCPCSCode[];
  coding_confidence?: number;
  completeness_score?: number;
  denial_risk_score?: number;
  denial_risk_reasons?: DenialRiskReason[];
  pdgm_hipps_code?: string;
  pdgm_clinical_group?: string;
  episode_payment_amount?: number;
  reviewer_id?: string;
  reviewer_notes?: string;
  approved_at?: string;
  clearinghouse_id?: string;
  submitted_at?: string;
  payer_id?: string;
  payer_name?: string;
  billed_amount?: number;
  paid_amount?: number;
  payer_response?: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface DocumentExcerpt {
  document_id: string;
  document_type: string;
  service_date?: string;
  excerpt: string;
  relevance_score: number;
}

export interface SuggestedCode {
  code: string;
  code_type: "icd10" | "cpt" | "hcpcs";
  description: string;
  confidence: number;
  supporting_text?: string;
}

export interface VerificationQueueItem {
  claim_id: string;
  patient_name: string;
  patient_dob?: string;
  patient_mrn?: string;
  payer_name?: string;
  payer_id?: string;
  episode_start_date?: string;
  episode_end_date?: string;
  icd10_codes: ICD10Code[];
  cpt_codes: CPTCode[];
  hcpcs_codes: HCPCSCode[];
  coding_confidence: number;
  completeness_score: number;
  denial_risk_score: number;
  denial_risk_level: RiskLevel;
  denial_risk_reasons: DenialRiskReason[];
  pdgm_info?: PDGMInfo;
  episode_payment_amount?: number;
  supporting_excerpts: DocumentExcerpt[];
  suggested_additional_codes: SuggestedCode[];
  queued_at: string;
  priority: ClaimPriority;
  source_document_count: number;
}

export interface FileUpload {
  upload_id: string;
  filename: string;
  file_size_bytes?: number;
  status: "uploaded" | "processing" | "completed" | "failed" | "partial";
  total_records?: number;
  processed_records?: number;
  failed_records?: number;
  uploaded_at: string;
  completed_at?: string;
  error?: string;
}

export interface DashboardMetrics {
  agency_id: string;
  as_of: string;
  claims: {
    total: number;
    by_status: Partial<Record<ClaimStatus, number>>;
    pending_review: number;
    approved: number;
    submitted: number;
    paid: number;
    denied: number;
  };
  revenue: {
    total_billed: number;
    total_paid: number;
    collection_rate: number;
  };
  quality: {
    clean_claim_rate: number;
    denial_rate: number;
    avg_denial_risk_score: number;
    avg_coding_confidence: number;
  };
  this_month: { claims_count: number; billed_amount: number };
  last_month: { claims_count: number; billed_amount: number };
  mom_change: { claims_pct: number; billed_pct: number };
}

export interface RevenueLiftMonth {
  month: string;
  claim_count: number;
  total_billed: number;
  total_paid: number;
  estimated_manual_billing: number;
  ai_revenue_lift: number;
  lift_percentage: number;
  avg_confidence: number;
}

export interface RevenueLiftData {
  agency_id: string;
  period_months: number;
  monthly_data: RevenueLiftMonth[];
  summary: { total_ai_revenue_lift: number; total_billed: number; avg_lift_percentage: number };
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ClaimApprovalRequest {
  reviewer_notes?: string;
  icd10_codes?: ICD10Code[];
  cpt_codes?: CPTCode[];
  hcpcs_codes?: HCPCSCode[];
}

export interface ClaimRejectionRequest {
  rejection_reason: string;
  reviewer_notes?: string;
}
