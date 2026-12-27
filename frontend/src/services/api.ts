// src/services/api.ts
// Thin typed client over the AURELIA backend API.
import type {
  FeedbackStatus,
  Finding,
  Policy,
  PolicyConflict,
  ProjectSummary,
  Report,
  Review,
  ReviewStage,
  ReviewVersion,
  StudentAwaitingFeedback,
  StudentPublishedFeedback,
  StudentReport,
  StudentSubmissionRow,
} from '../types';
import { TOKEN_KEY } from '../utils/auth';

const API_BASE = import.meta.env.VITE_API_URL || (import.meta.env.PROD ? "/api" : "http://localhost:8000/api");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export async function fetchApi<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem(TOKEN_KEY);
  const headers: Record<string, string> = {
    ...((options.headers as Record<string, string>) || {}),
  };

  // Don't set Content-Type for FormData (let the browser set the boundary)
  if (!(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${endpoint}`, { ...options, headers });

  if (!res.ok) {
    let detail = `HTTP Error ${res.status}`;
    try {
      const errData = await res.json();
      if (typeof errData?.detail === 'string') {
        detail = errData.detail;
      } else if (Array.isArray(errData?.errors) && errData.errors.length) {
        detail = errData.errors
          .map((e: { msg?: string }) => e.msg)
          .filter(Boolean)
          .join('; ') || detail;
      }
    } catch {
      // keep the status-based message
    }
    throw new ApiError(detail, res.status);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

async function downloadReport(
  reviewId: number | string,
  format: 'json' | 'docx' | 'pdf',
  audience: 'lecturer' | 'student',
) {
  const token = localStorage.getItem(TOKEN_KEY);
  const res = await fetch(
    `${API_BASE}/reports/${reviewId}/export?format=${format}&audience=${audience}`,
    { headers: token ? { Authorization: `Bearer ${token}` } : {} },
  );
  if (!res.ok) {
    let detail = `Export failed (${res.status})`;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      // ignore
    }
    throw new ApiError(detail, res.status);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `aurelia_review_${reviewId}_${audience}.${format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export const api = {
  // ── Auth ────────────────────────────────────────────────────────────────
  login: (email: string, password: string, role?: string) =>
    fetchApi<{
      access_token: string;
      user: {
        id: number;
        username: string;
        email: string;
        role: string;
        full_name?: string;
        department?: string;
        institution_id?: number;
        approval_status?: string;
        approval_reason?: string;
        applied_at?: string;
      };
    }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password, role }),
    }),
  register: (data: {
    username: string;
    email: string;
    password: string;
    role?: string;
    full_name?: string;
    department?: string;
    invite_token?: string;
  }) =>
    fetchApi<{
      access_token: string;
      user: {
        id: number;
        username: string;
        email: string;
        role: string;
        full_name?: string;
        department?: string;
        institution_id?: number;
        approval_status?: string;
        approval_reason?: string;
        applied_at?: string;
      };
    }>("/auth/register", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  getGoogleConfig: () => fetchApi<{ enabled: boolean; client_id: string | null }>("/auth/google-config"),
  loginWithGoogle: (credential: string, role = "student") =>
    fetchApi<{
      access_token: string;
      user: {
        id: number;
        username: string;
        email: string;
        role: string;
        full_name?: string;
        department?: string;
        institution_id?: number;
        approval_status?: string;
        approval_reason?: string;
        applied_at?: string;
      };
    }>("/auth/google", {
      method: "POST",
      body: JSON.stringify({ credential, role }),
    }),
  getMe: () =>
    fetchApi<{
      id: number;
      username: string;
      email: string;
      role: string;
      full_name?: string;
      department?: string;
      institution_id?: number;
      approval_status?: string;
      approval_reason?: string;
    }>("/auth/me"),

  // ── Documents ───────────────────────────────────────────────────────────
  uploadDocument: (file: File, documentType = "STUDENT_PAPER") => {
    const form = new FormData();
    form.append("file", file);
    form.append("document_type", documentType);
    return fetchApi<{ id: number; filename: string; content_type: string; upload_date: string; storage_path: string; document_type: string; file_size_bytes: number; submission_id?: number; version?: number }>("/documents", {
      method: "POST",
      body: form,
    });
  },
  getDocument: (id: number) =>
    fetchApi<{ id: number; filename: string; document_type: string; file_size_bytes: number }>(`/documents/${id}`),

  // ── Reviews ─────────────────────────────────────────────────────────────
  getReviews: (limit?: number, offset?: number) => {
    const params = new URLSearchParams();
    if (limit !== undefined) params.set("limit", String(limit));
    if (offset !== undefined) params.set("offset", String(offset));
    const qs = params.toString();
    return fetchApi<Review[]>(`/reviews${qs ? `?${qs}` : ""}`);
  },
  createReview: (
    documentId: number,
    title: string,
    studentName: string,
    options: { ruleId?: number; studentEmail?: string; submissionId?: number; runLlm?: boolean } = {},
  ) =>
    fetchApi<{ id: number; status: string; current_stage: string; message: string; version: number }>("/reviews", {
      method: "POST",
      body: JSON.stringify({
        document_id: documentId,
        title,
        student_name: studentName,
        rule_id: options.ruleId,
        student_email: options.studentEmail,
        submission_id: options.submissionId,
        run_llm: options.runLlm ?? true,
      }),
    }),
  getReview: (id: number | string) => fetchApi<Review>(`/reviews/${id}`),
  getReviewStatus: (id: number | string) =>
    fetchApi<{ review_id: number; status: string; current_stage: string; analyzer_status?: Record<string, string> | null; warnings?: string[] }>(`/reviews/${id}/status`),
  getReviewEvents: (id: number | string) =>
    fetchApi<{ review_id: number; status: string; current_stage: string; analyzer_status?: Record<string, string> | null; warnings?: string[]; stages: ReviewStage[] }>(`/reviews/${id}/events`),
  getReviewFindings: (id: number | string, filters: { status?: string; authority?: string } = {}) => {
    const params = new URLSearchParams();
    if (filters.status) params.set('status_filter', filters.status);
    if (filters.authority) params.set('authority', filters.authority);
    const query = params.toString();
    return fetchApi<Finding[]>(`/reviews/${id}/findings${query ? `?${query}` : ''}`);
  },
  getReviewReport: (id: number | string) => fetchApi<Report>(`/reports/${id}`),
  getStudentReport: (id: number | string) => fetchApi<StudentReport>(`/reports/${id}/student`),
  getReviewSummary: (id: number | string) => fetchApi<ProjectSummary>(`/reviews/${id}/summary`),
  getReviewVersions: (id: number | string) =>
    fetchApi<{ review_id: number; current_version: number; versions: ReviewVersion[] }>(`/reviews/${id}/versions`),
  getReviewHistory: (id: number | string) =>
    fetchApi<{ review_id: number; status: string; events: { type: string; at: string | null; detail?: string | null }[] }>(`/reviews/${id}/history`),
  publishReview: (id: number | string, lecturerNotes?: string) =>
    fetchApi<{ review_id: number; status: string; is_published: boolean; published_findings_count: number }>(`/reviews/${id}/publish`, {
      method: "POST",
      body: JSON.stringify({ lecturer_notes: lecturerNotes }),
    }),
  rerunReview: (id: number | string, runLlm = true) =>
    fetchApi<{ id: number; message: string; status: string }>(`/reviews/${id}/run?run_llm=${runLlm}`, { method: "POST" }),
  createDecision: (reviewId: number | string, action: string, note?: string) =>
    fetchApi(`/reviews/${reviewId}/decision`, {
      method: "POST",
      body: JSON.stringify({ action, note }),
    }),

  // ── Policies ────────────────────────────────────────────────────────────
  getPolicies: (reviewId?: number) =>
    fetchApi<{ policies: Policy[]; conflicts?: PolicyConflict[]; has_conflicts?: boolean }>(
      `/policies${reviewId ? `?review_id=${reviewId}` : ""}`,
    ),
  getPolicyConflicts: (reviewId?: number) =>
    fetchApi<{ conflict_count: number; hierarchy: string[]; conflicts: PolicyConflict[] }>(
      `/policies/conflicts${reviewId ? `?review_id=${reviewId}` : ""}`,
    ),
  parsePolicy: (naturalRule: string, reviewId?: number) =>
    fetchApi<{
      status?: string;
      policy_db_id?: number;
      policy_id?: string;
      target?: string;
      requirement?: string;
      constraints?: Record<string, unknown>;
      ambiguous_terms?: string[];
      clarification_needed?: string;
      reason?: string;
    }>("/policies/parse", {
      method: "POST",
      body: JSON.stringify({ natural_rule: naturalRule, review_id: reviewId }),
    }),
  confirmPolicy: (id: number, status: 'ACTIVE' | 'REJECTED' = 'ACTIVE') =>
    fetchApi<Policy>(`/policies/${id}/confirm`, { method: "POST", body: JSON.stringify({ status }) }),
  deletePolicy: (id: number) => fetchApi(`/policies/${id}`, { method: "DELETE" }),

  // ── Templates (FR-07 / Phase 11) ─────────────────────────────────────────
  uploadTemplate: (file: File, name?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (name) form.append("name", name);
    return fetchApi<{
      template_id: number;
      filename: string;
      status: string;
      inferred_policy_count: number;
      document_stats: Record<string, number | null>;
      candidate_policies: (Policy & { original_rule?: string; evidence?: string })[];
      message: string;
    }>("/templates/upload", { method: "POST", body: form });
  },
  getTemplates: (scope = "user", includeArchived = false) =>
    fetchApi<
      {
        id: number;
        filename: string;
        content_type: string;
        size_bytes: number;
        is_demo: boolean;
        is_archived: boolean;
        uploaded_by_id?: number | null;
        uploaded_at: string;
      }[]
    >(`/templates?scope=${scope}&include_archived=${includeArchived}`),
  archiveTemplate: (id: number) =>
    fetchApi<{ id: number; filename: string; is_archived: boolean; message: string }>(
      `/templates/${id}/archive`,
      { method: "POST" }
    ),

  // ── Findings (FR-18) ────────────────────────────────────────────────────
  getFinding: (findingId: number) => fetchApi<Finding>(`/findings/${findingId}`),
  approveFinding: (findingId: number, comment?: string) =>
    fetchApi<{ finding_id: number; status: string }>(`/findings/${findingId}/approve`, {
      method: "POST",
      body: JSON.stringify({ action: "APPROVE", comment }),
    }),
  rejectFinding: (findingId: number, comment?: string) =>
    fetchApi<{ finding_id: number; status: string }>(`/findings/${findingId}/reject`, {
      method: "POST",
      body: JSON.stringify({ action: "REJECT", comment }),
    }),
  modifyFinding: (findingId: number, severity?: string, recommendation?: string, comment?: string) =>
    fetchApi<{ finding_id: number; status: string; severity: string }>(`/findings/${findingId}/modify`, {
      method: "POST",
      body: JSON.stringify({ severity, recommendation, comment }),
    }),
  markFalsePositive: (findingId: number, comment?: string) =>
    fetchApi<{ finding_id: number; status: string }>(`/findings/${findingId}/false_positive`, {
      method: "POST",
      body: JSON.stringify({ comment }),
    }),
  escalateFinding: (findingId: number, comment?: string) =>
    fetchApi<{ finding_id: number; authority: string; status: string }>(`/findings/${findingId}/escalate`, {
      method: "POST",
      body: JSON.stringify({ comment }),
    }),
  commentOnFinding: (findingId: number, comment: string) =>
    fetchApi(`/findings/${findingId}/comment`, { method: "POST", body: JSON.stringify({ comment }) }),
  requestReanalysis: (findingId: number, comment?: string) =>
    fetchApi<{ review_id: number; message: string; reanalyze_endpoint: string }>(`/findings/${findingId}/request_reanalysis`, {
      method: "POST",
      body: JSON.stringify({ comment }),
    }),

  // ── Rules ───────────────────────────────────────────────────────────────
  getRules: () =>
    fetchApi<{
      id: number;
      title: string;
      description: string;
      version: string;
      raw_text?: string | null;
      active_policy?: {
        id: number;
        name: string;
        scoring_weights?: Record<string, number>;
        required_sections?: string[];
        checklists?: string[];
        format_rules?: Record<string, unknown>;
      } | null;
    }[]>("/rules"),
  uploadRule: (title: string, description?: string, file?: File, rawText?: string) => {
    const form = new FormData();
    form.append("title", title);
    if (description) form.append("description", description);
    if (rawText) form.append("raw_text", rawText);
    if (file) form.append("file", file);
    return fetchApi<{ id: number; title: string; description: string; version: string }>("/rules", {
      method: "POST",
      body: form,
    });
  },

  // ── Students (FR-20/FR-21) ──────────────────────────────────────────────
  getStudentSubmissions: (studentId: number) =>
    fetchApi<{
      student_id: number;
      student_name: string;
      latest_version: number;
      latest_submission: Record<string, unknown> | null;
      submissions: StudentSubmissionRow[];
    }>(`/students/${studentId}/submissions`),
  getStudentFeedback: (studentId: number) =>
    fetchApi<{
      student_id: number;
      published_review_count: number;
      awaiting_review_count: number;
      feedback: StudentPublishedFeedback[];
      awaiting: StudentAwaitingFeedback[];
    }>(`/students/${studentId}/feedback`),
  submitRevision: (studentId: number, file: File, title?: string, changelog?: string, previousReviewId?: number, projectGroupId?: number) => {
    const form = new FormData();
    form.append("file", file);
    if (title) form.append("title", title);
    if (changelog) form.append("changelog", changelog);
    if (previousReviewId) form.append("previous_review_id", String(previousReviewId));
    if (projectGroupId) form.append("project_group_id", String(projectGroupId));
    return fetchApi<{
      submission_id: number;
      review_id: number;
      document_id: number;
      title: string;
      version: number;
      status: string;
      feedback_status: FeedbackStatus;
      previous_review_id: number | null;
      previous_version: number | null;
      filename: string;
      message: string;
    }>(
      `/students/${studentId}/submissions`,
      { method: "POST", body: form },
    );
  },

  // ── Reports / exports (FR-24) ───────────────────────────────────────────
  exportLecturerReport: (id: number | string, format: 'json' | 'docx' | 'pdf' = 'pdf') =>
    downloadReport(id, format, 'lecturer'),
  exportStudentReport: (id: number | string, format: 'json' | 'docx' | 'pdf' = 'pdf') =>
    downloadReport(id, format, 'student'),

  // ── Project Groups (Phase 11) ───────────────────────────────────────────
  getGroups: () =>
    fetchApi<
      {
        id: number;
        name: string;
        description?: string;
        academic_year?: string;
        department?: string;
        institution_id?: number;
        lecturer_id: number;
        lecturer_name: string;
        member_count: number;
        created_at: string;
      }[]
    >("/groups"),
  getGroup: (id: number) =>
    fetchApi<{
      id: number;
      name: string;
      description?: string;
      academic_year?: string;
      department?: string;
      institution_id?: number;
      lecturer_id: number;
      lecturer_name: string;
      member_count: number;
      created_at: string;
      members: {
        id: number;
        student_id: number;
        student_name: string;
        student_email: string;
        assigned_at: string;
        is_active: boolean;
      }[];
    }>(`/groups/${id}`),
  createGroup: (data: {
    name: string;
    description?: string;
    academic_year?: string;
    department?: string;
  }) =>
    fetchApi<{
      id: number;
      name: string;
      description?: string;
      academic_year?: string;
      department?: string;
      member_count: number;
      created_at: string;
    }>("/groups", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  updateGroup: (
    id: number,
    data: { name?: string; description?: string; academic_year?: string; department?: string }
  ) =>
    fetchApi(`/groups/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    }),
  assignStudentToGroup: (groupId: number, studentId: number) =>
    fetchApi<{ message: string; member_id: number; group_id: number; student_id: number }>(
      `/groups/${groupId}/members`,
      { method: "POST", body: JSON.stringify({ student_id: studentId }) }
    ),
  batchAssignStudents: (groupId: number, studentIds: number[]) =>
    fetchApi<{
      message: string;
      group_id: number;
      added_count: number;
      skipped_count: number;
      added: { student_id: number; username: string; reassigned: boolean }[];
      skipped: { student_id: number; reason: string }[];
      total_active_members: number;
    }>(`/groups/${groupId}/members/batch`, {
      method: "POST",
      body: JSON.stringify({ student_ids: studentIds }),
    }),
  removeStudentFromGroup: (groupId: number, studentId: number) =>
    fetchApi<{ message: string; group_id: number; student_id: number }>(
      `/groups/${groupId}/members/${studentId}`,
      { method: "DELETE" }
    ),
  getStudentsDirectory: (groupId?: number, search?: string) => {
    const params = new URLSearchParams();
    if (groupId) params.append("group_id", String(groupId));
    if (search) params.append("search", search);
    return fetchApi<
      {
        id: number;
        username: string;
        email: string;
        full_name: string;
        department?: string;
        institution_id?: number;
        is_member: boolean;
      }[]
    >(`/groups/directory/students?${params.toString()}`);
  },

  // ── Invitations & College Enrollment (Phase 11) ──────────────────────────
  getInvitations: () =>
    fetchApi<
      {
        id: number;
        institution_id: number;
        institution_name: string;
        group_id?: number;
        group_name?: string;
        role: string;
        max_uses: number;
        used_count: number;
        is_revoked: boolean;
        is_expired: boolean;
        expires_at: string;
        created_at: string;
        created_by_name: string;
      }[]
    >("/invitations"),
  createInvitation: (data: {
    institution_id?: number;
    group_id?: number;
    max_uses?: number;
    valid_days?: number;
  }) =>
    fetchApi<{
      id: number;
      token: string;
      invitation_url: string;
      institution_id: number;
      institution_name: string;
      group_id?: number;
      group_name?: string;
      role: string;
      expires_at: string;
      max_uses: number;
      used_count: number;
      is_revoked: boolean;
    }>("/invitations", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  revokeInvitation: (id: number) =>
    fetchApi<{ message: string; id: number; is_revoked: boolean }>(`/invitations/${id}/revoke`, {
      method: "POST",
    }),
  verifyInvitation: (token: string) =>
    fetchApi<{
      valid: boolean;
      reason?: string;
      institution_name?: string;
      institution_code?: string;
      group_id?: number;
      group_name?: string;
      role?: string;
      expires_at?: string;
    }>(`/invitations/verify/${token}`),

  // ── Admin Management (Phase 11) ──────────────────────────────────────────
  getAdminApplications: (statusFilter = "ALL", search?: string) => {
    const params = new URLSearchParams();
    if (statusFilter) params.append("status", statusFilter);
    if (search) params.append("search", search);
    return fetchApi<
      {
        id: number;
        username: string;
        email: string;
        role: string;
        full_name?: string;
        department?: string;
        institution_id?: number;
        institution_name?: string;
        approval_status: string;
        approval_reason?: string;
        applied_at?: string;
        decided_at?: string;
        decided_by_name?: string;
      }[]
    >(`/admin/lecturer-applications?${params.toString()}`);
  },
  approveLecturerApplication: (userId: number) =>
    fetchApi<{ message: string; user_id: number; approval_status: string }>(
      `/admin/lecturer-applications/${userId}/approve`,
      { method: "POST" }
    ),
  rejectLecturerApplication: (userId: number, reason?: string) =>
    fetchApi<{ message: string; user_id: number; approval_status: string; reason?: string }>(
      `/admin/lecturer-applications/${userId}/reject`,
      { method: "POST", body: JSON.stringify({ reason }) }
    ),
  getAdminAuditLogs: (limit = 50) =>
    fetchApi<
      {
        id: number;
        actor_id: number;
        actor_name: string;
        actor_email: string;
        action: string;
        target_user_id?: number;
        target_name?: string;
        details?: Record<string, unknown>;
        created_at: string;
      }[]
    >(`/admin/audit-logs?limit=${limit}`),
  getAdminInstitutions: () =>
    fetchApi<
      {
        id: number;
        name: string;
        code: string;
        domain?: string;
        member_count: number;
        group_count: number;
        created_at: string;
      }[]
    >("/admin/institutions"),
  createAdminInstitution: (data: { name: string; code: string; domain?: string }) =>
    fetchApi<{ id: number; name: string; code: string; domain?: string; created_at: string }>(
      "/admin/institutions",
      { method: "POST", body: JSON.stringify(data) }
    ),
  getAdminStats: () =>
    fetchApi<{
      total_users: number;
      pending_lecturers: number;
      approved_lecturers: number;
      rejected_lecturers: number;
      total_students: number;
      total_groups: number;
      total_institutions: number;
      total_reviews: number;
    }>("/admin/stats"),

  getGroupSubmissions: (groupId: number) =>
    fetchApi<{
      id: number;
      title: string;
      filename: string;
      version: number;
      student_name: string;
      uploaded_at: string;
      document_id?: number | null;
      review_id?: number | null;
      review_status?: string | null;
      is_published?: boolean;
    }[]>(`/groups/${groupId}/submissions`),

  getClasses: () =>
    fetchApi<{
      id: number;
      name: string;
      department?: string | null;
      academic_year?: string | null;
      template_filename?: string | null;
      team_count: number;
    }[]>("/classes"),
  createClass: (data: { name: string; department?: string; academic_year?: string }) =>
    fetchApi<{ id: number; name: string }>("/classes", { method: "POST", body: JSON.stringify(data) }),
  getClass: (id: number) =>
    fetchApi<{
      id: number;
      name: string;
      template_id?: number | null;
      template_filename?: string | null;
      teams: { id: number; name: string; member_count: number }[];
    }>(`/classes/${id}`),
  createTeam: (classId: number, name: string) =>
    fetchApi<{ id: number; name: string }>(`/classes/${classId}/teams`, {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  uploadClassTemplate: (classId: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return fetchApi<{ class_id: number; template_id: number; filename: string; message: string }>(
      `/classes/${classId}/template`,
      { method: "POST", body: form },
    );
  },
  evaluateSubmission: (teamId: number, submissionId: number) =>
    fetchApi<{ review_id: number; status: string; message: string }>(
      `/classes/teams/${teamId}/submissions/${submissionId}/evaluate`,
      { method: "POST" },
    ),
  downloadDocument: async (documentId: number, filename: string) => {
    const token = localStorage.getItem(TOKEN_KEY);
    const res = await fetch(`${API_BASE}/documents/${documentId}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new ApiError(`Could not open ${filename}.`, res.status);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  },

  // ── Health ──────────────────────────────────────────────────────────────
  health: () => fetchApi<{ status: string }>("/health"),
};
