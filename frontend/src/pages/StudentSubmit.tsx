import { useEffect, useMemo, useState } from 'react';
import { useNavigate, Link, useSearchParams } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { FeedbackStatusBadge } from '../components/ui/StatusBadge';
import { api } from '../services/api';
import type { StudentSubmissionRow } from '../types';
import { getAuthUser } from '../utils/auth';
import { titleFromFilename, validateReportFile } from '../utils/fileValidation';

const NEW_PROJECT = 'new';

export default function StudentSubmit() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [changelog, setChangelog] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [submissions, setSubmissions] = useState<StudentSubmissionRow[]>([]);
  const [target, setTarget] = useState<string>(searchParams.get('resubmit') || NEW_PROJECT);
  const [teams, setTeams] = useState<{ id: number; name: string }[]>([]);
  const [teamId, setTeamId] = useState<string>('');

  useEffect(() => {
    const studentId = getAuthUser()?.id;
    if (!studentId) return;
    api.getStudentSubmissions(Number(studentId))
      .then((data) => setSubmissions(data.submissions || []))
      .catch(() => setSubmissions([]));
    api.getGroups()
      .then((rows) => {
        setTeams(rows.map((row) => ({ id: row.id, name: row.name })));
        if (rows.length === 1) setTeamId(String(rows[0].id));
      })
      .catch(() => setTeams([]));
  }, []);

  const projects = useMemo(
    () => submissions.filter((row) => row.is_latest_version && row.review_id > 0),
    [submissions],
  );
  const revising = projects.find((row) => String(row.review_id) === target) || null;

  const applyFile = (file: File | null) => {
    const problem = validateReportFile(file);
    if (problem) {
      setError(problem);
      setSelectedFile(null);
      return;
    }
    setError(null);
    setSelectedFile(file);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const problem = validateReportFile(selectedFile);
    if (problem || !selectedFile) {
      setError(problem);
      return;
    }
    const studentId = getAuthUser()?.id;
    if (!studentId) {
      setError('Please sign in again before uploading.');
      return;
    }
    if (teams.length === 0) {
      setError('Your lecturer has not added you to a team yet.');
      return;
    }
    if (!teamId) {
      setError('Select the team this report belongs to.');
      return;
    }

    setIsSubmitting(true);
    setError(null);
    try {
      const result = await api.submitRevision(
        Number(studentId),
        selectedFile,
        revising ? revising.title : titleFromFilename(selectedFile.name),
        changelog.trim() || undefined,
        revising ? revising.review_id : undefined,
        teamId ? Number(teamId) : undefined,
      );
      setNotice(
        `${result.title} · version ${result.version} received. Feedback will appear once your lecturer publishes it.`,
      );
      setTimeout(() => navigate('/student'), 1200);
    } catch (err: unknown) {
      setIsSubmitting(false);
      setError(err instanceof Error ? err.message : 'Upload failed.');
    }
  };

  return (
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      <div className="grain" aria-hidden="true" />
      <AureliaHeader />

      <main className="flex-1 max-w-3xl w-full mx-auto px-6 pt-24 pb-20 space-y-8 relative z-10">
        <div className="flex items-center gap-2 text-xs text-white/45">
          <Link to="/student" className="hover:text-white">← Dashboard</Link>
          <span>/</span>
          <span className="text-white">{revising ? 'Submit revision' : 'Submit report'}</span>
        </div>

        <div>
          <h1 className="text-3xl font-medium tracking-tight">
            {revising ? `Submit version ${revising.version + 1} of ${revising.title}` : 'Upload your report'}
          </h1>
          <p className="text-sm text-white/55 mt-2">Choose a PDF or DOCX file. Your lecturer will evaluate it after you upload. A changelog is optional.</p>
        </div>

        <form onSubmit={handleSubmit} className="rounded-xl border border-white/15 bg-black/70 p-8 space-y-6">
          {projects.length > 0 && (
            <div className="space-y-2">
              <label htmlFor="submission-target" className="block text-xs uppercase tracking-wider text-white/50">
                This upload is
              </label>
              <select
                id="submission-target"
                value={revising ? target : NEW_PROJECT}
                onChange={(e) => setTarget(e.target.value)}
                className="w-full bg-white/[0.03] border border-white/15 rounded-lg p-3 text-sm text-white"
              >
                <option value={NEW_PROJECT} className="bg-black">A new report (starts at version 1)</option>
                {projects.map((row) => (
                  <option key={row.review_id} value={String(row.review_id)} className="bg-black">
                    A revision of "{row.title}" (becomes v{row.version + 1})
                  </option>
                ))}
              </select>
              {revising && (
                <div className="flex flex-wrap items-center gap-2 text-xs text-white/55">
                  <span>Current version v{revising.version}:</span>
                  <FeedbackStatusBadge status={revising.feedback_status} />
                  <span>
                    {revising.feedback_status === 'PUBLISHED'
                      ? 'Its published feedback stays attached to that version.'
                      : 'Your lecturer has not published feedback for it yet.'}
                  </span>
                </div>
              )}
            </div>
          )}

          <div className="border border-dashed border-white/20 hover:border-white/50 p-10 text-center relative rounded-lg">
            <input
              type="file"
              accept=".pdf,.docx"
              onChange={(e) => applyFile(e.target.files?.[0] || null)}
              className="absolute inset-0 opacity-0 cursor-pointer w-full h-full"
            />
            <div className="text-sm font-medium">{selectedFile ? selectedFile.name : 'Drop or choose a PDF / DOCX file'}</div>
            <div className="text-xs text-white/45 mt-1">Maximum size 25 MB</div>
          </div>

          {teams.length === 0 && (
            <p className="text-xs text-amber-200">Your lecturer has not added you to a team yet. Ask them to add you before uploading.</p>
          )}

          {teams.length > 0 && (
            <div>
              <label htmlFor="team-select" className="block text-xs uppercase tracking-wider text-white/50 mb-1.5">Team</label>
              <select
                id="team-select"
                value={teamId}
                onChange={(e) => setTeamId(e.target.value)}
                className="w-full bg-white/[0.03] border border-white/15 rounded-lg p-3 text-sm text-white"
              >
                <option value="">Select your team</option>
                {teams.map((team) => (
                  <option key={team.id} value={team.id}>{team.name}</option>
                ))}
              </select>
            </div>
          )}

          <div>
            <label className="block text-xs uppercase tracking-wider text-white/50 mb-1.5">Changelog (optional)</label>
            <textarea
              rows={3}
              value={changelog}
              onChange={(e) => setChangelog(e.target.value)}
              placeholder={revising ? 'What did you change in response to the feedback?' : 'What changed in this version?'}
              className="w-full bg-white/[0.03] border border-white/15 rounded-lg p-3 text-sm text-white"
            />
          </div>

          {error && <div className="p-3 border border-red-500/30 bg-red-500/10 text-xs text-red-300">{error}</div>}
          {notice && <div className="p-3 border border-emerald-500/30 bg-emerald-500/10 text-xs text-emerald-300">{notice}</div>}

          <button type="submit" disabled={isSubmitting} className="w-full btn btn-solid h-12 text-xs font-semibold uppercase">
            {isSubmitting ? 'Uploading...' : revising ? `Submit version ${revising.version + 1}` : 'Submit report'}
          </button>
        </form>
      </main>
    </div>
  );
}
