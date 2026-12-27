// src/types/index.ts
// Central type definitions for AURELIA.
// These mirror the backend vocabulary in app/services/vocabulary.py — keep the
// string unions in step with the API contract.

export type Severity = 'CRITICAL' | 'MAJOR' | 'MINOR' | 'INFO';

export type FindingStatus =
  | 'DETECTED'
  | 'VERIFIED'
  | 'SUPPORTED'
  | 'INSUFFICIENT'
  | 'CONTRADICTED'
  | 'APPROVED'
  | 'REJECTED'
  | 'MODIFIED'
  | 'FALSE_POSITIVE'
  | 'PUBLISHED';

/** Findings still waiting for a lecturer decision. */
export const AWAITING_DECISION_STATUSES: FindingStatus[] = [
  'DETECTED', 'VERIFIED', 'SUPPORTED', 'INSUFFICIENT', 'CONTRADICTED',
];

export type FindingStatusFilter =
  | 'ALL' | 'AWAITING' | 'CONTRADICTED' | 'INSUFFICIENT' | 'APPROVED' | 'DISMISSED' | 'PUBLISHED';

export const FINDING_STATUS_FILTERS: { id: FindingStatusFilter; label: string; statuses: FindingStatus[] | null }[] = [
  { id: 'ALL', label: 'All statuses', statuses: null },
  { id: 'AWAITING', label: 'Awaiting decision', statuses: AWAITING_DECISION_STATUSES },
  { id: 'CONTRADICTED', label: 'Contradicted', statuses: ['CONTRADICTED'] },
  { id: 'INSUFFICIENT', label: 'Insufficient evidence', statuses: ['INSUFFICIENT'] },
  { id: 'APPROVED', label: 'Approved / edited', statuses: ['APPROVED', 'MODIFIED'] },
  { id: 'DISMISSED', label: 'Rejected / false positive', statuses: ['REJECTED', 'FALSE_POSITIVE'] },
  { id: 'PUBLISHED', label: 'Published', statuses: ['PUBLISHED'] },
];

export function matchesStatusFilter(status: string | null | undefined, filter: FindingStatusFilter): boolean {
  const entry = FINDING_STATUS_FILTERS.find((f) => f.id === filter);
  if (!entry || !entry.statuses) return true;
  return entry.statuses.includes(String(status || '').toUpperCase() as FindingStatus);
}

/** Lecturer-side summary of what is still open on a review. */
export interface ReviewAttention {
  awaiting_decision: number;
  lecturer_judgement: number;
  contradicted: number;
  insufficient: number;
  approved_unpublished: number;
  published: number;
}

/** Where a finding or evidence item sits in the Structured Document Tree. */
export interface SdtLocation {
  page?: number | null;
  section?: string | null;
  node_id?: string | null;
  char_start?: number | null;
  char_end?: number | null;
  bounding_box?: { x0: number; y0: number; x1: number; y1: number } | null;
  span_verified?: boolean | null;
}

/** PRD FR-16 authority tiers. */
export type Authority = 'AUTOMATIC' | 'QUALIFIED_AI' | 'LECTURER';

/** Student-facing publication state of one submission version (FR-19/FR-20). */
export type FeedbackStatus = 'PUBLISHED' | 'AWAITING_LECTURER' | 'SUBMITTED';

export interface StudentSubmissionRow {
  review_id: number;
  submission_id?: number;
  version: number;
  title: string;
  status: string;
  is_published: boolean;
  feedback_status: FeedbackStatus;
  is_latest_version: boolean;
  superseded_by_version: number | null;
  published_at?: string | null;
  created_at?: string | null;
  findings_count: number;
  published_findings_count: number;
  document?: { id: number | null; filename: string } | null;
}

export interface StudentFeedbackItem {
  issue: string;
  category: string;
  severity: string;
  location?: unknown;
  location_page?: number | null;
  location_section?: string | null;
  applicable_rule?: string | null;
  explanation?: string | null;
  recommendation?: string | null;
  status: string;
}

export interface StudentPublishedFeedback {
  review_id: number;
  version: number;
  title: string;
  feedback_status: FeedbackStatus;
  is_published: true;
  is_latest_version: boolean;
  superseded_by_version: number | null;
  published_at?: string | null;
  lecturer_notes?: string | null;
  item_count: number;
  items: StudentFeedbackItem[];
}

export interface StudentAwaitingFeedback {
  review_id: number;
  version: number;
  title: string;
  feedback_status: FeedbackStatus;
  is_latest_version: boolean;
  superseded_by_version: number | null;
  submitted_at?: string | null;
}

export const AUTHORITY_LEVELS: Authority[] = ['AUTOMATIC', 'QUALIFIED_AI', 'LECTURER'];

export interface AuthorityPresentation {
  authority: Authority;
  level: 1 | 2 | 3;
  label: string;
  shortLabel: string;
  meaning: string;
}

export const AUTHORITY_PRESENTATION: Record<Authority, AuthorityPresentation> = {
  AUTOMATIC: {
    authority: 'AUTOMATIC',
    level: 3,
    label: 'Level 3 · Automatic',
    shortLabel: 'AUTOMATIC',
    meaning: 'Deterministic check — fully verifiable from the document.',
  },
  QUALIFIED_AI: {
    authority: 'QUALIFIED_AI',
    level: 2,
    label: 'Level 2 · Qualified AI',
    shortLabel: 'QUALIFIED AI',
    meaning: 'Needs lecturer verification before it can be trusted.',
  },
  LECTURER: {
    authority: 'LECTURER',
    level: 1,
    label: 'Level 1 · Lecturer',
    shortLabel: 'LECTURER',
    meaning: 'Requires human academic judgment.',
  },
};

export function normalizeAuthority(value?: string | null): Authority {
  const key = String(value || '').trim().toUpperCase();
  if (key === 'AUTOMATIC' || key === 'LEVEL_3' || key === 'LEVEL3') return 'AUTOMATIC';
  if (key === 'QUALIFIED_AI' || key === 'QUALIFIED' || key === 'LEVEL_2' || key === 'LEVEL2') return 'QUALIFIED_AI';
  return 'LECTURER';
}

/** PRD FR-15 claim categories. */
export type ClaimType =
  | 'STRUCTURAL'
  | 'FORMATTING'
  | 'FIGURE_COMPLIANCE'
  | 'TABLE_COMPLIANCE'
  | 'REFERENCE_COMPLIANCE'
  | 'CONTENT_COMPLETENESS'
  | 'SEMANTIC_ASSESSMENT'
  | 'ACADEMIC_QUALITY'
  | 'INNOVATION'
  | 'RESEARCH_SIGNIFICANCE';

export interface Document {
  id: number;
  filename: string;
  document_type: string;
  file_size_bytes?: number;
  content_type?: string;
  upload_date?: string;
  storage_path?: string;
  submission_id?: number;
  version?: number;
}

export interface Evidence {
  id?: number;
  observation?: string;
  value?: unknown;
  method?: string;
  extraction_method?: string;
  confidence: number;
  location?: {
    page?: number | string;
    section?: string;
    element_id?: string;
  } | string;
  page?: number | null;
  section?: string | null;
  policy_id?: string | null;
  quote?: string | null;
  source?: string;
  relevance_score?: number;
  verification_notes?: string;
}

export interface Finding {
  id: number;
  review_id?: number;
  agent?: string;
  finding_code?: string | null;
  title?: string | null;
  claim: string;
  quote?: string | null;
  category: ClaimType | string;
  claim_type?: ClaimType | string | null;
  severity: Severity;
  location?: Record<string, unknown> | string | null;
  location_page?: number | null;
  location_section?: string | null;
  node_id?: string | null;
  char_start?: number | null;
  char_end?: number | null;
  bounding_box?: Record<string, number> | null;
  span_verified?: boolean | null;
  status: FindingStatus;
  authority: Authority;
  sufficiency?: 'SUFFICIENT' | 'INSUFFICIENT' | null;
  decision?: string | null;
  recommendation?: string | null;
  policy_id?: string | null;
  confidence?: number;
  evidence_sufficient?: boolean;
  evidence_count?: number;
  reason?: Record<string, any> | null;
  evidence?: Evidence[];
  created_at?: string;
}

export interface Policy {
  id: number;
  policy_id?: string | null;
  code?: string | null;
  review_id?: number | null;
  target: string;
  requirement: string;
  constraints?: Record<string, unknown>;
  obligation: string;
  source: string;
  status: string;
  created_at?: string;
}

export interface PolicyConflict {
  requirement_key: string;
  target: string;
  requirement: string;
  sources: {
    policy_id: number;
    code?: string | null;
    source: string;
    status: string;
    constraints?: Record<string, unknown>;
  }[];
  resolved_by?: string | null;
  effective_policy?: Policy | null;
  resolution_reason?: string | null;
}

export interface Review {
  id: number;
  title?: string;
  project_title?: string;
  student_name: string;
  student_id?: number | null;
  department?: string;
  academic_year?: string;
  status: string;
  current_stage?: string;
  overall_score?: number;
  format_score?: number;
  content_score?: number;
  innovation_score?: number;
  consistency_score?: number;
  confidence_score?: number;
  routing_decision?: string;
  document_id?: number;
  document_filename?: string;
  version?: number;
  submission_version?: number;
  findings_count?: number;
  finding_count?: number;
  verified_count?: number;
  needs_review_count?: number;
  is_published?: boolean;
  published_at?: string | null;
  lecturer_notes?: string | null;
  summary?: string | null;
  warnings?: string[];
  analyzer_status?: Record<string, string> | null;
  document_stats?: Record<string, number | null> | null;
  created_at?: string;
  completed_at?: string | null;
  document?: { id: number; filename: string; type: string; size_bytes?: number } | null;
  rule?: { id: number; title: string; version: string } | null;
  findings?: Finding[];
  decisions?: { id: number; review_id: number; action: string; note?: string | null; created_at?: string }[];
}

export interface ReportMetrics {
  total?: number;
  verified_automatic?: number;
  qualified_ai?: number;
  supported?: number;
  needs_review?: number;
  insufficient_evidence?: number;
  contradicted?: number;
  approved?: number;
  modified?: number;
  rejected?: number;
  published?: number;
  overall_score?: number;
  format_score?: number;
  content_score?: number;
  innovation_score?: number;
  consistency_score?: number;
  confidence_score?: number;
  routing_decision?: string;
}

/** Mirrors GET /api/reports/{id}. */
export interface Report {
  report_type: 'LECTURER';
  generated_at: string;
  review: {
    id: number;
    title: string;
    student_name: string;
    status: string;
    version?: number;
    submission_version?: number;
    is_published?: boolean;
    published_at?: string | null;
    lecturer_notes?: string | null;
    summary?: string | null;
    created_at?: string | null;
    completed_at?: string | null;
  };
  document?: { id: number; filename: string; type: string } | null;
  document_stats?: Record<string, number | null> | null;
  metrics: ReportMetrics;
  analyzer_status?: Record<string, string> | null;
  warnings?: string[];
  counts: {
    total: number;
    verified_automatic: number;
    qualified_ai: number;
    needs_review: number;
    insufficient_evidence: number;
    contradicted: number;
    decided: number;
  };
  verified_findings: Finding[];
  qualified_findings: Finding[];
  lecturer_judgement_findings: Finding[];
  insufficient_findings: Finding[];
  contradicted_findings: Finding[];
  decided_findings: Finding[];
  all_findings: Finding[];
  project_summary?: ProjectSummary | null;
}

/** Mirrors GET /api/reports/{id}/student. */
export interface StudentReport {
  report_type: 'STUDENT';
  generated_at: string;
  review_id: number;
  title: string;
  student_name: string;
  version?: number;
  published_at?: string | null;
  lecturer_notes?: string | null;
  summary: string;
  item_count: number;
  items: {
    issue: string;
    category: string;
    severity: Severity;
    status: FindingStatus;
    location?: string | null;
    applicable_rule?: string | null;
    explanation?: string | null;
    evidence?: Evidence[];
    recommendation?: string | null;
  }[];
}

/** Mirrors GET /api/reviews/{id}/summary — may report unavailability. */
export interface ProjectSummary {
  review_id?: number;
  available?: boolean;
  reason?: string;
  title?: string;
  student?: string;
  department?: string;
  document_stats?: Record<string, number | null> | null;
  problem?: string;
  objectives?: string[];
  solution?: string;
  methodology?: string;
  technologies?: string[];
  datasets?: string[];
  results?: string;
  conclusion?: string;
  claimed_contribution?: string;
  simple_explanation?: string;
  key_points?: string[];
  viva_questions?: string[];
}

export interface ReviewVersion {
  review_id: number;
  version: number;
  title: string;
  status: string;
  is_published: boolean;
  overall_score?: number | null;
  document_filename?: string | null;
  created_at?: string | null;
  findings_count: number;
  severity_counts: Record<Severity, number>;
}

export interface ReviewStage {
  stage: string;
  status: 'idle' | 'running' | 'done' | 'failed';
  index: number;
  total: number;
}

export interface Agent {
  id: string;
  name: string;
  description: string;
  iconName: string;
  capabilities: string[];
  status: 'ACTIVE' | 'IDLE' | 'ANALYZING';
  findingsCount: number;
}
