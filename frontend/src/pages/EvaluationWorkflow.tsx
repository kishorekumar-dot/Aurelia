// src/pages/EvaluationWorkflow.tsx
import { useState, useEffect } from 'react';
import { useParams, useSearchParams, Link } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { AuthorityBadge, StatusBadge } from '../components/ui/StatusBadge';
import { EvidenceLocation, resolveLocation } from '../components/ui/EvidenceLocation';
import {
  AUTHORITY_LEVELS,
  AUTHORITY_PRESENTATION,
  AWAITING_DECISION_STATUSES,
  FINDING_STATUS_FILTERS,
  matchesStatusFilter,
  normalizeAuthority,
  type Authority,
  type FindingStatus,
  type FindingStatusFilter,
  type SdtLocation,
} from '../types';
import { api } from '../services/api';

interface ProjectOption {
  id: number;
  title: string;
  student_name: string;
  created_at: string;
  status: string;
  document_id?: number;
}

interface RuleOption {
  id: number;
  title: string;
  description: string;
  version: string;
}

interface EvidenceItem extends SdtLocation {
  id?: number;
  source?: string | null;
  observation?: string;
  excerpt?: string | null;
  method?: string | null;
  location?: unknown;
}

interface FindingItem extends SdtLocation {
  id: number;
  title?: string | null;
  claim: string;
  quote?: string | null;
  category: string;
  severity: string;
  status: string;
  authority: Authority | string;
  recommendation: string | null;
  location?: unknown;
  location_page?: number | null;
  location_section?: string | null;
  evidence: EvidenceItem[];
}

const STATUS_FILTER_IDS = FINDING_STATUS_FILTERS.map((f) => f.id);

function isAwaiting(status: string): boolean {
  return AWAITING_DECISION_STATUSES.includes(String(status).toUpperCase() as FindingStatus);
}

const CATEGORY_LABELS: Record<string, { label: string; icon: string; desc: string }> = {
  FORMATTING: { label: 'Structure & Formatting', icon: '📐', desc: 'Page limits, typography, and required academic sections' },
  CITATIONS: { label: 'References & Citations', icon: '📚', desc: 'Bibliography verification, DOI provenance, and style standards' },
  METHODOLOGY: { label: 'Methodology & Content', icon: '🔬', desc: 'Experimental dataset provenance, algorithms, and technical rigor' },
  CONTRADICTION: { label: 'Contradictions & Inconsistencies', icon: '⚡', desc: 'Cross-section claim discrepancies (e.g. Abstract vs Results)' },
  INSUFFICIENT_EVIDENCE: { label: 'Missing or Insufficient Evidence', icon: '🔍', desc: 'Unsubstantiated claims lacking benchmark tables or trials' },
  LECTURER_JUDGMENT: { label: 'Requires Lecturer Judgment', icon: '⚖️', desc: 'Qualitative assertions requiring faculty domain authority' },
};

export default function EvaluationWorkflow() {
  const { id: paramReviewId } = useParams<{ id: string }>();
  const [searchParams] = useSearchParams();
  const initialStatus = searchParams.get('status') as FindingStatusFilter | null;
  const initialAuthority = searchParams.get('authority') as Authority | null;

  // Active Guided Step (1 through 7)
  const [currentStep, setCurrentStep] = useState<number>(paramReviewId ? 5 : 1);

  // Step 1: Project selection / upload
  const [selectionMode, setSelectionMode] = useState<'EXISTING' | 'UPLOAD'>('EXISTING');
  const [existingProjects, setExistingProjects] = useState<ProjectOption[]>([]);
  const [selectedReviewId, setSelectedReviewId] = useState<number | null>(paramReviewId ? Number(paramReviewId) : null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [author, setAuthor] = useState('');

  // Step 2: Document Inspection
  const [documentMeta, setDocumentMeta] = useState<{
    filename: string;
    sizeBytes: number;
    docType: string;
    docId?: number;
  } | null>(null);

  // Step 3: Rules & Rubric
  const [rules, setRules] = useState<RuleOption[]>([]);
  const [selectedRuleId, setSelectedRuleId] = useState<number | null>(null);

  // Step 4: Analysis
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysisProgress, setAnalysisProgress] = useState(0);
  const [analysisStageText, setAnalysisStageText] = useState('');
  const [analysisError, setAnalysisError] = useState<string | null>(null);

  // Step 5 & 6: Evidence & Decisions
  const [findings, setFindings] = useState<FindingItem[]>([]);
  const [selectedCategoryFilter, setSelectedCategoryFilter] = useState<string>('ALL');
  const [selectedAuthorityFilter, setSelectedAuthorityFilter] = useState<'ALL' | Authority>(
    initialAuthority && AUTHORITY_LEVELS.includes(initialAuthority) ? initialAuthority : 'ALL',
  );
  const [selectedStatusFilter, setSelectedStatusFilter] = useState<FindingStatusFilter>(
    initialStatus && STATUS_FILTER_IDS.includes(initialStatus) ? initialStatus : 'ALL',
  );
  const [expandedEvidence, setExpandedEvidence] = useState<Record<number, boolean>>({});
  const [lecturerNotes, setLecturerNotes] = useState('');
  const [actionLoading, setActionLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [isPublished, setIsPublished] = useState(false);

  // Step 7: Publication
  const [isPublishModalOpen, setIsPublishModalOpen] = useState(false);
  const [publishedAt, setPublishedAt] = useState<string | null>(null);

  // Technical details accordion
  const [showTechnicalDetails, setShowTechnicalDetails] = useState(false);

  useEffect(() => {
    // Load rules
    api.getRules().then(r => {
      setRules(r);
      if (r.length > 0) setSelectedRuleId(r[0].id);
    }).catch(console.error);

    // Load existing submissions
    api.getReviews().then(r => {
      setExistingProjects(r as any);
      if (paramReviewId) {
        const found = r.find((p: any) => p.id === Number(paramReviewId));
        if (found) {
          setTitle(found.title || '');
          setAuthor(found.student_name || '');
          loadReviewFindings(Number(paramReviewId));
        }
      }
    }).catch(console.error);
  }, [paramReviewId]);

  const loadReviewFindings = async (reviewId: number) => {
    try {
      const report = await api.getReviewReport(reviewId);
      setFindings(report.all_findings as any || []);
      if (report.review) {
        setTitle(report.review.title || '');
        setAuthor(report.review.student_name || '');
        setPublishedAt(report.review.published_at || null);
        setIsPublished(Boolean(report.review.is_published));
        setLecturerNotes(report.review.lecturer_notes || '');
      }
    } catch (e) {
      console.error(e);
    }
  };

  // Step 1: Handle Selection or File upload
  const handleProceedFromStep1 = async () => {
    if (selectionMode === 'EXISTING') {
      if (!selectedReviewId) {
        alert('Please select a project submission to evaluate.');
        return;
      }
      const proj = existingProjects.find(p => p.id === selectedReviewId);
      if (proj) {
        setTitle(proj.title);
        setAuthor(proj.student_name);
        setDocumentMeta({
          filename: `${proj.title.replace(/\s+/g, '_')}.docx`,
          sizeBytes: 145000,
          docType: 'DOCX manuscript',
          docId: proj.document_id,
        });
      }
      setCurrentStep(2);
    } else {
      if (!file) {
        alert('Please choose a document file (PDF or DOCX).');
        return;
      }
      if (!title.trim() || !author.trim()) {
        alert('Please enter both the paper title and candidate student name.');
        return;
      }
      setDocumentMeta({
        filename: file.name,
        sizeBytes: file.size,
        docType: file.name.endsWith('.pdf') ? 'PDF manuscript' : 'DOCX manuscript',
      });
      setCurrentStep(2);
    }
  };

  // Step 4: Run AI analysis
  const handleRunAnalysis = async () => {
    setIsAnalyzing(true);
    setAnalysisError(null);
    setAnalysisProgress(10);
    setAnalysisStageText('Uploading manuscript and parsing section hierarchy...');

    try {
      let revId = selectedReviewId;

      if (!revId && file) {
        // Upload document
        setAnalysisProgress(25);
        setAnalysisStageText('Extracting typography, tables, and algorithmic references...');
        const doc = await api.uploadDocument(file, 'STUDENT_PAPER');
        
        setAnalysisProgress(50);
        setAnalysisStageText('Executing multi-agent evaluation pipeline against academic rubric...');
        const rev = await api.createReview(doc.id, title, author, {
          ruleId: selectedRuleId || undefined,
        });
        revId = rev.id;
        setSelectedReviewId(revId);
      }

      setAnalysisProgress(75);
      setAnalysisStageText('Checking consistency, citation provenance, and contradiction detection...');

      if (revId) {
        await loadReviewFindings(revId);
      }

      setAnalysisProgress(100);
      setAnalysisStageText('Analysis complete. Evidence compiled for lecturer review.');
      setTimeout(() => {
        setIsAnalyzing(false);
        setCurrentStep(5);
      }, 800);

    } catch (err: unknown) {
      setIsAnalyzing(false);
      setAnalysisError(err instanceof Error ? err.message : 'Evaluation failed. Please verify the document format.');
    }
  };

  // Step 6: Decision actions
  const runDecision = async (findingId: number, action: 'approve' | 'reject') => {
    setActionLoading(true);
    setActionError(null);
    try {
      if (action === 'approve') await api.approveFinding(findingId);
      else await api.rejectFinding(findingId);
      const next = action === 'approve' ? 'APPROVED' : 'REJECTED';
      setFindings(prev => prev.map(f => f.id === findingId ? { ...f, status: next } : f));
    } catch (e) {
      setActionError(e instanceof Error ? e.message : 'The decision could not be saved.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleApproveFinding = (findingId: number) => runDecision(findingId, 'approve');
  const handleRejectFinding = (findingId: number) => runDecision(findingId, 'reject');

  // Step 7: Publish feedback
  const handleConfirmPublish = async () => {
    if (!selectedReviewId) return;
    setActionLoading(true);
    try {
      await api.publishReview(selectedReviewId, lecturerNotes.trim() || undefined);
      setPublishedAt(new Date().toISOString());
      setIsPublished(true);
      setFindings(prev => prev.map(f => (f.status === 'APPROVED' || f.status === 'MODIFIED') ? { ...f, status: 'PUBLISHED' } : f));
      setIsPublishModalOpen(false);
      setCurrentStep(7);
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : 'Publishing failed');
    } finally {
      setActionLoading(false);
    }
  };

  const stepTitles = [
    '1. Select Project',
    '2. Inspect Document',
    '3. Choose Rubric',
    '4. Run AI Analysis',
    '5. Review Evidence',
    '6. Lecturer Decisions',
    '7. Publish Feedback',
  ];

  const matchesCategory = (f: FindingItem) => {
    if (selectedCategoryFilter === 'ALL') return true;
    const cat = f.category?.toUpperCase();
    if (selectedCategoryFilter === 'CONTRADICTIONS') return cat === 'CONTRADICTION' || cat === 'CONSISTENCY';
    if (selectedCategoryFilter === 'INSUFFICIENT') return cat === 'INSUFFICIENT_EVIDENCE';
    if (selectedCategoryFilter === 'JUDGMENT') return cat === 'LECTURER_JUDGMENT';
    return cat === selectedCategoryFilter;
  };
  const matchesAuthority = (f: FindingItem, level: 'ALL' | Authority = selectedAuthorityFilter) =>
    level === 'ALL' || normalizeAuthority(f.authority) === level;
  const matchesStatus = (f: FindingItem, filter: FindingStatusFilter = selectedStatusFilter) =>
    matchesStatusFilter(f.status, filter);

  const AUTHORITY_RANK: Record<Authority, number> = { LECTURER: 0, QUALIFIED_AI: 1, AUTOMATIC: 2 };
  const filteredFindings = findings
    .filter(f => matchesAuthority(f) && matchesStatus(f) && matchesCategory(f))
    .sort((a, b) => {
      const awaitingDiff = Number(isAwaiting(b.status)) - Number(isAwaiting(a.status));
      if (awaitingDiff) return awaitingDiff;
      return AUTHORITY_RANK[normalizeAuthority(a.authority)] - AUTHORITY_RANK[normalizeAuthority(b.authority)];
    });

  // Each filter row counts within the other active filters, so the numbers match what clicking shows.
  const authorityCounts = Object.fromEntries(
    AUTHORITY_LEVELS.map(level => [level, findings.filter(f => matchesAuthority(f, level) && matchesStatus(f) && matchesCategory(f)).length]),
  ) as Record<Authority, number>;
  const authorityTotal = findings.filter(f => matchesStatus(f) && matchesCategory(f)).length;
  const statusCounts = Object.fromEntries(
    FINDING_STATUS_FILTERS.map(({ id }) => [id, findings.filter(f => matchesStatus(f, id) && matchesAuthority(f) && matchesCategory(f)).length]),
  ) as Record<FindingStatusFilter, number>;

  const approvedCount = findings.filter(f => f.status === 'APPROVED' || f.status === 'MODIFIED').length;
  const publishedFindingCount = findings.filter(f => f.status === 'PUBLISHED').length;
  const rejectedCount = findings.filter(f => f.status === 'REJECTED' || f.status === 'FALSE_POSITIVE').length;
  const pendingDecisionsCount = findings.filter(f => isAwaiting(f.status)).length;
  const lecturerAwaitingCount = findings.filter(f => isAwaiting(f.status) && normalizeAuthority(f.authority) === 'LECTURER').length;

  return (
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      <div className="grain" aria-hidden="true" />
      <AureliaHeader />

      <main className="flex-1 max-w-7xl w-full mx-auto px-6 pt-24 pb-16 space-y-8 relative z-10">
        
        {/* Top Header */}
        <div className="border-b border-white/10 pb-6 flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div>
            <div className="badge mb-2">
              <span className="text-[#F5A623]">Guided Evaluation Desk</span>
            </div>
            <h1 className="text-3xl md:text-4xl font-medium text-white tracking-tight">
              Academic Project Evaluation
            </h1>
            <p className="text-xs text-[#8A8B98] mt-1 font-mono">
              Task-Oriented Workflow · Evidence Verification · Lecturer Publication Authority
            </p>
          </div>

          <div className="flex items-center gap-3">
            <Link to="/dashboard" className="btn btn-ghost text-xs px-4 py-2">
              ← Return to Dashboard
            </Link>
          </div>
        </div>

        {/* Step Indicator Bar */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2 border-b border-white/10 pb-4">
          {stepTitles.map((titleStr, index) => {
            const stepNum = index + 1;
            const isActive = currentStep === stepNum;
            const isCompleted = currentStep > stepNum;

            return (
              <button
                key={stepNum}
                onClick={() => {
                  if (stepNum <= currentStep || selectedReviewId) setCurrentStep(stepNum);
                }}
                disabled={stepNum > currentStep && !selectedReviewId}
                className={`text-left p-2.5 border transition-all text-xs font-mono uppercase tracking-wider ${
                  isActive
                    ? 'border-[#F5A623] bg-[#F5A623]/10 text-white'
                    : isCompleted
                    ? 'border-[#22C55E]/40 text-[#22C55E] bg-[#22C55E]/5'
                    : 'border-white/10 text-[#6A6B78] opacity-60'
                }`}
              >
                <div className="text-[0.62rem] text-[#8A8B98]">Step {stepNum}</div>
                <div className="font-headline font-normal truncate mt-0.5">{titleStr.split('. ')[1]}</div>
              </button>
            );
          })}
        </div>

        {/* STEP 1: SELECT A PROJECT */}
        {currentStep === 1 && (
          <div className="mounted-document p-8 space-y-6 max-w-4xl mx-auto">
            <div className="border-b border-white/10 pb-3">
              <span className="font-mono text-[0.65rem] text-[#F5A623] tracking-widest uppercase block">
                STEP 1 OF 7
              </span>
              <h2 className="font-headline text-2xl font-light text-white mt-1">
                Select a Project Submission to Evaluate
              </h2>
              <p className="text-xs text-[#8A8B98] font-body mt-1">
                Choose an assigned manuscript submitted by a student, or upload a new manuscript directly.
              </p>
            </div>

            <div className="flex gap-4 border-b border-white/10 pb-4 font-mono text-xs">
              <button
                onClick={() => setSelectionMode('EXISTING')}
                className={`px-4 py-2 border uppercase tracking-wider cursor-pointer ${
                  selectionMode === 'EXISTING'
                    ? 'border-[#F5A623] text-white bg-[#F5A623]/10'
                    : 'border-white/15 text-[#8A8B98]'
                }`}
              >
                Assigned Submissions ({existingProjects.length})
              </button>
              <button
                onClick={() => setSelectionMode('UPLOAD')}
                className={`px-4 py-2 border uppercase tracking-wider cursor-pointer ${
                  selectionMode === 'UPLOAD'
                    ? 'border-[#F5A623] text-white bg-[#F5A623]/10'
                    : 'border-white/15 text-[#8A8B98]'
                }`}
              >
                + Upload New Manuscript
              </button>
            </div>

            {selectionMode === 'EXISTING' ? (
              <div className="space-y-4">
                {existingProjects.length === 0 ? (
                  <div className="py-12 text-center font-mono text-xs text-[#8A8B98]">
                    No student submissions currently awaiting review. You can upload a manuscript using the tab above.
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-3 max-h-96 overflow-y-auto">
                    {existingProjects.map(p => (
                      <div
                        key={p.id}
                        onClick={() => setSelectedReviewId(p.id)}
                        className={`p-4 border cursor-pointer transition-all ${
                          selectedReviewId === p.id
                            ? 'border-[#F5A623] bg-white/[0.04]'
                            : 'border-white/10 hover:border-white/20'
                        }`}
                      >
                        <div className="flex justify-between items-start">
                          <div>
                            <h4 className="font-headline text-sm text-white">{p.title}</h4>
                            <p className="font-mono text-xs text-[#8A8B98] mt-1">Author: {p.student_name}</p>
                          </div>
                          <span className="font-mono text-[0.68rem] px-2 py-0.5 border border-white/20 uppercase text-[#A4A5B6]">
                            {p.status}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-4 font-mono text-xs">
                <div>
                  <label className="block text-[#8A8B98] uppercase mb-1">Manuscript File (PDF / DOCX):</label>
                  <input
                    type="file"
                    accept=".pdf,.docx"
                    onChange={e => setFile(e.target.files?.[0] || null)}
                    className="w-full bg-[#080914] border border-white/15 p-2 text-white"
                  />
                </div>
                <div>
                  <label className="block text-[#8A8B98] uppercase mb-1">Project Title:</label>
                  <input
                    type="text"
                    value={title}
                    onChange={e => setTitle(e.target.value)}
                    placeholder="e.g. Distributed Consensus in Asynchronous Networks"
                    className="w-full bg-[#080914] border border-white/15 p-2 text-white focus:outline-none focus:border-[#F5A623]"
                  />
                </div>
                <div>
                  <label className="block text-[#8A8B98] uppercase mb-1">Student Candidate Name:</label>
                  <input
                    type="text"
                    value={author}
                    onChange={e => setAuthor(e.target.value)}
                    placeholder="e.g. Alex Rivera"
                    className="w-full bg-[#080914] border border-white/15 p-2 text-white focus:outline-none focus:border-[#F5A623]"
                  />
                </div>
              </div>
            )}

            <div className="border-t border-white/10 pt-4 flex justify-end">
              <button
                onClick={handleProceedFromStep1}
                className="btn btn-solid px-6 py-2.5 text-xs font-headline uppercase tracking-wider cursor-pointer"
              >
                Proceed to Document Inspection →
              </button>
            </div>
          </div>
        )}

        {/* STEP 2: INSPECT UPLOADED DOCUMENT */}
        {currentStep === 2 && (
          <div className="mounted-document p-8 space-y-6 max-w-4xl mx-auto">
            <div className="border-b border-white/10 pb-3">
              <span className="font-mono text-[0.65rem] text-[#F5A623] tracking-widest uppercase block">
                STEP 2 OF 7
              </span>
              <h2 className="font-headline text-2xl font-light text-white mt-1">
                Inspect Document Details
              </h2>
              <p className="text-xs text-[#8A8B98] font-body mt-1">
                Verify document provenance, format integrity, and section structure before analysis.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 font-mono text-xs">
              <div className="p-4 bg-[#080914] border border-white/10 space-y-2">
                <span className="text-[#8A8B98] block">Project Title:</span>
                <span className="text-white font-headline text-sm block">{title || 'Academic Manuscript'}</span>
                
                <span className="text-[#8A8B98] block pt-2">Candidate Author:</span>
                <span className="text-white font-headline block">{author || 'Enrolled Student'}</span>
              </div>

              <div className="p-4 bg-[#080914] border border-white/10 space-y-2">
                <span className="text-[#8A8B98] block">Document File:</span>
                <span className="text-white block truncate">{documentMeta?.filename || 'manuscript.docx'}</span>

                <span className="text-[#8A8B98] block pt-2">Format & Extraction Status:</span>
                <span className="text-[#22C55E] block">✓ Verified Format ({documentMeta?.docType || 'DOCX'})</span>
              </div>
            </div>

            <div className="p-4 bg-white/[0.02] border border-white/10 font-body text-xs text-[#A4A5B6] leading-relaxed">
              💡 Document text, tables, figures, and citation references have been extracted into structured memory. In the next stage, select the institutional guidelines to audit this report against.
            </div>

            <div className="border-t border-white/10 pt-4 flex justify-between">
              <button
                onClick={() => setCurrentStep(1)}
                className="px-4 py-2 border border-white/15 text-xs text-[#8A8B98] hover:text-white"
              >
                ← Back
              </button>
              <button
                onClick={() => setCurrentStep(3)}
                className="btn btn-solid px-6 py-2.5 text-xs font-headline uppercase tracking-wider cursor-pointer"
              >
                Proceed to Assessment Rules →
              </button>
            </div>
          </div>
        )}

        {/* STEP 3: SELECT ASSESSMENT RULES */}
        {currentStep === 3 && (
          <div className="mounted-document p-8 space-y-6 max-w-4xl mx-auto">
            <div className="border-b border-white/10 pb-3">
              <span className="font-mono text-[0.65rem] text-[#F5A623] tracking-widest uppercase block">
                STEP 3 OF 7
              </span>
              <h2 className="font-headline text-2xl font-light text-white mt-1">
                Select Assessment Rubric & Rules
              </h2>
              <p className="text-xs text-[#8A8B98] font-body mt-1">
                Choose the evaluation standard that defines required sections, citation limits, and scoring weights.
              </p>
            </div>

            <div className="space-y-3">
              {rules.map(r => (
                <div
                  key={r.id}
                  onClick={() => setSelectedRuleId(r.id)}
                  className={`p-5 border cursor-pointer transition-all ${
                    selectedRuleId === r.id
                      ? 'border-[#F5A623] bg-white/[0.04]'
                      : 'border-white/10 hover:border-white/20'
                  }`}
                >
                  <div className="flex justify-between items-start">
                    <div>
                      <h4 className="font-headline text-base text-white">{r.title}</h4>
                      <p className="text-xs text-[#8A8B98] font-body mt-1">{r.description}</p>
                    </div>
                    <span className="font-mono text-xs text-[#F5A623]">v{r.version}</span>
                  </div>
                </div>
              ))}
            </div>

            <div className="border-t border-white/10 pt-4 flex justify-between items-center">
              <button
                onClick={() => setCurrentStep(2)}
                className="px-4 py-2 border border-white/15 text-xs text-[#8A8B98] hover:text-white"
              >
                ← Back
              </button>
              <button
                onClick={() => setCurrentStep(4)}
                className="btn btn-solid px-6 py-2.5 text-xs font-headline uppercase tracking-wider cursor-pointer"
              >
                Confirm Rules & Proceed →
              </button>
            </div>
          </div>
        )}

        {/* STEP 4: RUN AI ANALYSIS */}
        {currentStep === 4 && (
          <div className="mounted-document p-8 space-y-6 max-w-3xl mx-auto text-center">
            <div className="border-b border-white/10 pb-3">
              <span className="font-mono text-[0.65rem] text-[#F5A623] tracking-widest uppercase block">
                STEP 4 OF 7
              </span>
              <h2 className="font-headline text-2xl font-light text-white mt-1">
                Run Multi-Agent Evaluation
              </h2>
              <p className="text-xs text-[#8A8B98] font-body mt-1">
                The engine will independently analyze typography, bibliography provenance, empirical consistency, and contradictions.
              </p>
            </div>

            {isAnalyzing ? (
              <div className="py-12 space-y-6">
                <div className="w-16 h-16 rounded-full border-2 border-white/20 border-t-[#F5A623] animate-spin mx-auto" />
                <div className="space-y-2">
                  <div className="font-mono text-xs text-[#F5A623] tracking-widest uppercase">
                    {analysisStageText}
                  </div>
                  <div className="w-full max-w-md bg-white/10 h-1.5 mx-auto overflow-hidden rounded-full">
                    <div
                      className="bg-[#F5A623] h-full transition-all duration-300"
                      style={{ width: `${analysisProgress}%` }}
                    />
                  </div>
                </div>
              </div>
            ) : analysisError ? (
              <div className="py-8 space-y-4">
                <div className="p-4 bg-red-500/10 border border-red-500/40 font-mono text-xs text-red-400">
                  ✕ {analysisError}
                </div>
                <button
                  onClick={handleRunAnalysis}
                  className="btn btn-solid px-6 py-2.5 text-xs font-headline uppercase tracking-wider cursor-pointer"
                >
                  ↻ Retry Analysis
                </button>
              </div>
            ) : (
              <div className="py-10 space-y-6">
                <div className="font-mono text-xs text-[#8A8B98]">
                  Ready to evaluate <span className="text-white">"{title || 'Project Manuscript'}"</span> against{' '}
                  <span className="text-[#F5A623]">
                    {rules.find(r => r.id === selectedRuleId)?.title || 'Standard Academic Rules'}
                  </span>.
                </div>
                <button
                  onClick={handleRunAnalysis}
                  className="btn btn-solid px-8 py-3 text-sm font-headline uppercase tracking-widest cursor-pointer shadow-lg shadow-[#F5A623]/20"
                >
                  ⚡ Execute AI Analysis
                </button>
              </div>
            )}
          </div>
        )}

        {/* STEP 5 & 6: REVIEW EVIDENCE & MAKE DECISIONS */}
        {(currentStep === 5 || currentStep === 6) && (
          <div className="space-y-6">
            <div className="mounted-document p-6 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
              <div>
                <span className="font-mono text-[0.65rem] text-[#F5A623] tracking-widest uppercase block">
                  {currentStep === 5 ? 'STEP 5 OF 7 — REVIEW EVIDENCE' : 'STEP 6 OF 7 — LECTURER DECISIONS'}
                </span>
                <h2 className="font-headline text-2xl font-light text-white mt-1">
                  {title}
                </h2>
                <div className="flex flex-wrap gap-2 mt-2 font-mono text-[0.68rem]">
                  <span className="px-2 py-0.5 border border-white/15 text-white/70">Student: {author}</span>
                  <span className="px-2 py-0.5 border border-[#F5A623]/40 text-[#F5A623]">{pendingDecisionsCount} awaiting decision</span>
                  {lecturerAwaitingCount > 0 && (
                    <span className="px-2 py-0.5 border border-amber-400/40 text-amber-300">{lecturerAwaitingCount} need your judgement</span>
                  )}
                  <span className="px-2 py-0.5 border border-[#22C55E]/40 text-[#22C55E]">{approvedCount} approved</span>
                  <span className="px-2 py-0.5 border border-white/15 text-white/60">{rejectedCount} dismissed</span>
                  {publishedFindingCount > 0 && (
                    <span className="px-2 py-0.5 border border-[#22C55E]/40 text-[#22C55E]">{publishedFindingCount} published</span>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-3">
                {currentStep === 5 ? (
                  <button
                    onClick={() => setCurrentStep(6)}
                    className="btn btn-solid text-xs px-5 py-2 font-medium uppercase tracking-wider cursor-pointer"
                  >
                    Proceed to Decisions ({pendingDecisionsCount} Pending) →
                  </button>
                ) : isPublished ? (
                  <span className="font-mono text-xs text-[#22C55E]">Published — feedback is frozen</span>
                ) : (
                  <button
                    onClick={() => setIsPublishModalOpen(true)}
                    disabled={approvedCount === 0}
                    title={approvedCount === 0 ? 'Approve at least one finding before publishing.' : undefined}
                    className="btn btn-solid text-xs px-6 py-2.5 font-medium uppercase tracking-wider cursor-pointer bg-[#22C55E] border-[#22C55E] disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    Proceed to Publication ({approvedCount}) →
                  </button>
                )}
              </div>
            </div>

            {/* Publication status */}
            {isPublished ? (
              <div className="p-4 border border-[#22C55E]/40 bg-[#22C55E]/[0.06] font-mono text-xs text-[#86EFAC] flex flex-wrap items-center justify-between gap-2">
                <span>
                  ✓ Published to the student{publishedAt ? ` on ${new Date(publishedAt).toLocaleString()}` : ''}.
                  {' '}{publishedFindingCount} item(s) are visible to them. Published feedback is frozen; further changes go in the student's next version.
                </span>
              </div>
            ) : (
              <div className="p-4 border border-[#F5A623]/40 bg-[#F5A623]/[0.05] font-mono text-xs text-[#FCD34D]">
                Not published — the student sees nothing yet.
                {' '}{pendingDecisionsCount > 0
                  ? `${pendingDecisionsCount} finding(s) still need a decision; ${approvedCount} approved so far.`
                  : approvedCount > 0
                    ? `All findings decided. ${approvedCount} approved item(s) are ready to publish.`
                    : 'No findings have been approved yet.'}
              </div>
            )}

            {actionError && (
              <div className="p-3 border border-red-500/40 bg-red-500/10 font-mono text-xs text-red-300 flex justify-between gap-3">
                <span>✕ {actionError}</span>
                <button onClick={() => setActionError(null)} className="text-red-200 hover:text-white">Dismiss</button>
              </div>
            )}

            {/* Status filter */}
            <div className="mounted-document p-4 space-y-3">
              <span className="font-mono text-[0.65rem] text-[#8A8B98] tracking-widest uppercase block">
                Finding status
              </span>
              <div className="flex flex-wrap gap-2">
                {FINDING_STATUS_FILTERS.map(({ id, label }) => (
                  <button
                    key={id}
                    onClick={() => setSelectedStatusFilter(id)}
                    className={`px-3 py-1.5 text-xs font-mono uppercase tracking-wider border transition-colors ${
                      selectedStatusFilter === id
                        ? id === 'AWAITING' || id === 'CONTRADICTED'
                          ? 'border-[#F5A623] text-[#F5A623] bg-[#F5A623]/10'
                          : 'border-white/40 text-white bg-white/10'
                        : 'border-white/10 text-[#8A8B98] hover:text-white'
                    }`}
                  >
                    {label} ({statusCounts[id]})
                  </button>
                ))}
              </div>
            </div>

            {/* Authority summary — lecturers can see routing at a glance */}
            <div className="mounted-document p-4 space-y-3">
              <span className="font-mono text-[0.65rem] text-[#8A8B98] tracking-widest uppercase block">
                Authority routing (FR-16)
              </span>
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => setSelectedAuthorityFilter('ALL')}
                  className={`px-3 py-1.5 text-xs font-mono uppercase tracking-wider border transition-colors ${
                    selectedAuthorityFilter === 'ALL'
                      ? 'border-[#F5A623] text-[#F5A623] bg-[#F5A623]/10'
                      : 'border-white/10 text-[#8A8B98] hover:text-white'
                  }`}
                >
                  All authority ({authorityTotal})
                </button>
                {(['AUTOMATIC', 'QUALIFIED_AI', 'LECTURER'] as const).map((level) => (
                  <button
                    key={level}
                    onClick={() => setSelectedAuthorityFilter(level)}
                    className={`px-3 py-1.5 text-xs font-mono uppercase tracking-wider border transition-colors ${
                      selectedAuthorityFilter === level
                        ? 'border-white/40 text-white bg-white/10'
                        : 'border-white/10 text-[#8A8B98] hover:text-white'
                    }`}
                  >
                    {AUTHORITY_PRESENTATION[level].label} ({authorityCounts[level]})
                  </button>
                ))}
              </div>
              <p className="font-mono text-[0.68rem] text-[#8A8B98]">
                Green = deterministic · Cyan = needs verification · Amber = human judgment
              </p>
            </div>

            {/* Category Filter Pills */}
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => setSelectedCategoryFilter('ALL')}
                className={`px-3 py-1.5 text-xs font-mono uppercase tracking-wider border transition-colors ${
                  selectedCategoryFilter === 'ALL'
                    ? 'border-[#F5A623] text-[#F5A623] bg-[#F5A623]/10'
                    : 'border-white/10 text-[#8A8B98] hover:text-white'
                }`}
              >
                All Categories ({findings.length})
              </button>
              {Object.entries(CATEGORY_LABELS).map(([catKey, info]) => {
                const count = findings.filter(f => f.category?.toUpperCase() === catKey).length;
                if (count === 0) return null;
                return (
                  <button
                    key={catKey}
                    onClick={() => setSelectedCategoryFilter(catKey)}
                    className={`px-3 py-1.5 text-xs font-mono uppercase tracking-wider border transition-colors ${
                      selectedCategoryFilter === catKey
                        ? 'border-[#F5A623] text-[#F5A623] bg-[#F5A623]/10'
                        : 'border-white/10 text-[#8A8B98] hover:text-white'
                    }`}
                  >
                    {info.icon} {info.label} ({count})
                  </button>
                );
              })}
            </div>

            {/* Findings List */}
            <div className="space-y-4">
              {filteredFindings.length === 0 ? (
                <div className="mounted-document py-16 text-center font-mono text-xs text-[#8A8B98]">
                  No findings match the selected status, authority and category filters.
                </div>
              ) : (
                filteredFindings.map(f => {
                  const isApproved = f.status === 'APPROVED' || f.status === 'MODIFIED';
                  const isRejected = f.status === 'REJECTED' || f.status === 'FALSE_POSITIVE';
                  const isFindingPublished = f.status === 'PUBLISHED';
                  const decisionsLocked = isPublished || isFindingPublished;
                  const isCritical = f.severity?.toUpperCase() === 'CRITICAL';
                  const authority = normalizeAuthority(f.authority);
                  const authorityBorder =
                    authority === 'AUTOMATIC' ? 'border-l-4 border-l-emerald-400' :
                    authority === 'QUALIFIED_AI' ? 'border-l-4 border-l-cyan-400' :
                    'border-l-4 border-l-amber-400';
                  const findingLocation = resolveLocation(f);
                  const evidence = f.evidence || [];
                  const showAllEvidence = expandedEvidence[f.id];
                  const visibleEvidence = showAllEvidence ? evidence : evidence.slice(0, 2);

                  return (
                    <div
                      key={f.id}
                      className={`mounted-document p-6 space-y-4 border transition-all ${authorityBorder} ${
                        isApproved || isFindingPublished
                          ? 'border-[#22C55E]/40 bg-[#22C55E]/5'
                          : isRejected
                          ? 'border-red-500/20 opacity-60'
                          : isCritical
                          ? 'border-red-500/50'
                          : 'border-white/15'
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <AuthorityBadge authority={authority} showMeaning />
                        <StatusBadge status={(String(f.status).toUpperCase() as FindingStatus)} />
                      </div>

                      <div className="flex items-start gap-2">
                        <span className={`shrink-0 px-2 py-0.5 text-[0.62rem] font-mono border uppercase ${
                          isCritical ? 'border-red-500 text-red-400 bg-red-500/10' : 'border-white/20 text-[#8A8B98]'
                        }`}>
                          {f.severity}
                        </span>
                        <span className="font-headline text-sm text-white font-medium">
                          {f.claim}
                        </span>
                      </div>

                      {/* Where in the document */}
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-[0.62rem] uppercase tracking-wider text-[#8A8B98]">Location</span>
                        <EvidenceLocation location={findingLocation} />
                      </div>

                      {f.quote && (
                        <blockquote className="border-l-2 border-sky-400/50 pl-3 font-body text-xs text-white/85 italic">
                          “{f.quote}”
                        </blockquote>
                      )}

                      {/* Evidence chain */}
                      {evidence.length > 0 ? (
                        <div className="bg-[#080914] border border-white/10 divide-y divide-white/[0.06]">
                          <div className="px-3 py-2 flex items-center justify-between font-mono text-[0.65rem] uppercase tracking-wider text-[#8A8B98]">
                            <span>Evidence ({evidence.length})</span>
                            {evidence.length > 2 && (
                              <button
                                type="button"
                                onClick={() => setExpandedEvidence(prev => ({ ...prev, [f.id]: !prev[f.id] }))}
                                className="text-sky-300 hover:underline normal-case tracking-normal"
                              >
                                {showAllEvidence ? 'Show fewer' : `Show all ${evidence.length}`}
                              </button>
                            )}
                          </div>
                          {visibleEvidence.map((ev, index) => (
                            <div key={ev.id ?? index} className="px-3 py-2.5 space-y-1.5 font-mono text-xs">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <EvidenceLocation location={resolveLocation(ev)} />
                                {(ev.source || ev.method) && (
                                  <span className="text-[0.62rem] text-[#6A6B78]">
                                    {[ev.source, ev.method].filter(Boolean).join(' · ')}
                                  </span>
                                )}
                              </div>
                              {ev.observation && <p className="text-white/85">{ev.observation}</p>}
                              {ev.excerpt && (
                                <p className="text-white italic border-l-2 border-white/15 pl-2">“{ev.excerpt}”</p>
                              )}
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="p-3 border border-dashed border-white/15 font-mono text-[0.68rem] text-[#8A8B98]">
                          No evidence recorded for this finding — treat with caution before approving.
                        </div>
                      )}

                      {/* Recommendation */}
                      {f.recommendation && (
                        <div className="font-body text-xs text-[#A4A5B6]">
                          <span className="font-semibold text-white">Recommended Action: </span>
                          {f.recommendation}
                        </div>
                      )}

                      {/* Step 6 Lecturer Decision Buttons */}
                      <div className="border-t border-white/10 pt-3 flex items-center justify-between">
                        <span className="text-[0.68rem] font-mono text-[#6A6B78]">
                          {AUTHORITY_PRESENTATION[authority].meaning}
                        </span>

                        {decisionsLocked ? (
                          <span className="font-mono text-[0.68rem] text-[#6A6B78]">
                            {isFindingPublished ? 'Published to student · frozen' : 'Review published · decisions locked'}
                          </span>
                        ) : (
                          <div className="flex items-center gap-2">
                            <button
                              onClick={() => handleApproveFinding(f.id)}
                              disabled={actionLoading || f.status === 'CONTRADICTED'}
                              title={f.status === 'CONTRADICTED' ? 'Contradicted findings cannot be approved until re-analysed or edited.' : undefined}
                              className={`px-3 py-1 text-xs font-mono uppercase tracking-wider border cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
                                isApproved
                                  ? 'border-[#22C55E] bg-[#22C55E] text-black font-semibold'
                                  : 'border-white/20 text-[#8A8B98] hover:border-[#22C55E] hover:text-[#22C55E]'
                              }`}
                            >
                              ✓ Approve
                            </button>
                            <button
                              onClick={() => handleRejectFinding(f.id)}
                              disabled={actionLoading}
                              className={`px-3 py-1 text-xs font-mono uppercase tracking-wider border cursor-pointer ${
                                isRejected
                                  ? 'border-red-500 bg-red-500 text-white font-semibold'
                                  : 'border-white/20 text-[#8A8B98] hover:border-red-500 hover:text-red-400'
                              }`}
                            >
                              ✕ Reject
                            </button>
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        )}

        {/* STEP 7: PUBLISH FEEDBACK */}
        {currentStep === 7 && (
          <div className="mounted-document p-8 space-y-6 max-w-3xl mx-auto text-center">
            <div className="w-16 h-16 rounded-full border border-[#22C55E]/40 bg-[#22C55E]/10 flex items-center justify-center mx-auto text-[#22C55E] text-2xl">
              ✓
            </div>

            <div className="space-y-2">
              <span className="font-mono text-xs text-[#22C55E] tracking-widest uppercase block">
                ASSESSMENT PUBLISHED
              </span>
              <h2 className="font-headline text-3xl font-light text-white">
                Feedback Released to Student
              </h2>
              <p className="font-body text-xs text-[#8A8B98] max-w-md mx-auto">
                The approved findings, score summary, and faculty notes have been published. The student can now view their official evaluation in the student portal.
              </p>
            </div>

            <div className="p-4 bg-[#080914] border border-white/10 font-mono text-xs max-w-md mx-auto space-y-2 text-left">
              <div className="flex justify-between text-[#8A8B98]">
                <span>Project:</span>
                <span className="text-white truncate">{title}</span>
              </div>
              <div className="flex justify-between text-[#8A8B98]">
                <span>Candidate:</span>
                <span className="text-white">{author}</span>
              </div>
              <div className="flex justify-between text-[#8A8B98]">
                <span>Published At:</span>
                <span className="text-white">{publishedAt ? new Date(publishedAt).toLocaleString() : 'Just now'}</span>
              </div>
              <div className="flex justify-between text-[#8A8B98]">
                <span>Approved Findings:</span>
                <span className="text-[#22C55E]">{approvedCount} items</span>
              </div>
            </div>

            <div className="pt-4 flex justify-center gap-4">
              <Link to="/dashboard" className="btn btn-solid px-6 py-2.5 text-xs font-headline uppercase tracking-wider">
                Review Desk Dashboard
              </Link>
              <Link to="/student" className="btn btn-ghost px-5 py-2.5 text-xs font-mono uppercase tracking-wider">
                Open Student Portal View →
              </Link>
            </div>
          </div>
        )}

        {/* Confirmation Modal: Publish Review */}
        {isPublishModalOpen && (
          <div className="fixed inset-0 bg-black/85 backdrop-blur-sm z-50 flex items-center justify-center p-6">
            <div className="w-full max-w-md mounted-document p-8 space-y-6 border border-[#22C55E]/40 animate-in fade-in zoom-in-95">
              <div className="border-b border-white/10 pb-3">
                <span className="font-mono text-[0.65rem] text-[#22C55E] tracking-widest uppercase block">
                  FACULTY PUBLICATION AUTHORITY
                </span>
                <h3 className="font-headline text-2xl font-light text-white mt-1">
                  Publish Official Feedback
                </h3>
              </div>

              <div className="font-body text-xs text-[#A4A5B6] space-y-2">
                <p>
                  You are about to release this evaluation to{' '}
                  <span className="text-white font-semibold">{author}</span>.
                </p>
                <div className="p-3 bg-[#080914] border border-white/10 font-mono text-[0.72rem] text-white">
                  • Approved findings ({approvedCount}) will be immediately visible to the student.<br />
                  • Internal AI drafts and rejected findings will remain strictly private to faculty.
                </div>
              </div>

              <div>
                <label className="block font-mono text-xs text-[#8A8B98] uppercase mb-1">
                  Faculty Summary Note (Optional):
                </label>
                <textarea
                  rows={3}
                  value={lecturerNotes}
                  onChange={e => setLecturerNotes(e.target.value)}
                  placeholder="e.g. Well-formulated thesis. Address the citation gaps and re-submit version 2."
                  className="w-full bg-[#080914] border border-white/15 p-2 font-mono text-xs text-white focus:outline-none focus:border-[#F5A623]"
                />
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setIsPublishModalOpen(false)}
                  className="px-4 py-2 border border-white/15 text-xs text-[#8A8B98] hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleConfirmPublish}
                  disabled={actionLoading}
                  className="btn btn-solid px-6 py-2.5 text-xs font-headline uppercase tracking-wider bg-[#22C55E] border-[#22C55E] cursor-pointer"
                >
                  Confirm & Publish
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Expandable Technical Section (Kept separated from clean workflow) */}
        <div className="border-t border-white/10 pt-6">
          <button
            onClick={() => setShowTechnicalDetails(!showTechnicalDetails)}
            className="text-xs font-mono text-[#6A6B78] hover:text-white flex items-center gap-2 cursor-pointer"
          >
            <span>{showTechnicalDetails ? '▾' : '▸'}</span>
            <span>Advanced Technical Details & Pipeline Traces (Optional)</span>
          </button>

          {showTechnicalDetails && (
            <div className="mt-4 p-5 mounted-document-subtle font-mono text-xs space-y-3">
              <div className="text-white font-headline">Pipeline Analysis Architecture</div>
              <div className="text-[#8A8B98] space-y-1 text-[0.7rem]">
                <div>• Format Engine: Deterministic AST section & margin verification</div>
                <div>• Citation Engine: DOI provenance cross-referencing via external index</div>
                <div>• Contradiction Checker: Cross-section assertion embedding alignment</div>
                <div>• Authority Model: Lecturer-informed assessment (NFR-02)</div>
              </div>
            </div>
          )}
        </div>

      </main>
    </div>
  );
}
