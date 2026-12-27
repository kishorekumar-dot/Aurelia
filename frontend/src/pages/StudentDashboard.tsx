import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { FeedbackStatusBadge } from '../components/ui/StatusBadge';
import { api } from '../services/api';
import type { StudentSubmissionRow } from '../types';
import { getAuthUser } from '../utils/auth';

function formatDate(value?: string | null): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toLocaleDateString();
}

export default function StudentDashboard() {
  const user = getAuthUser();
  const [name, setName] = useState(user?.name || 'Student');
  const [submissions, setSubmissions] = useState<StudentSubmissionRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const studentId = user?.id;
    if (!studentId) {
      setLoading(false);
      setError('Please sign in again.');
      return;
    }
    api.getStudentSubmissions(Number(studentId))
      .then((data) => {
        setName(data.student_name || user?.name || 'Student');
        setSubmissions([...(data.submissions || [])].reverse());
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : 'Could not load submissions.');
      })
      .finally(() => setLoading(false));
  }, [user?.id, user?.name]);

  const latest = submissions[0];
  const publishedCount = submissions.filter((row) => row.feedback_status === 'PUBLISHED').length;
  const awaitingCount = submissions.length - publishedCount;

  return (
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      <div className="grain" aria-hidden="true" />
      <AureliaHeader />

      <main className="flex-1 max-w-6xl w-full mx-auto px-6 pt-24 pb-16 space-y-8 relative z-10">
        <div className="border-b border-white/10 pb-6 flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div>
            <p className="text-xs uppercase tracking-wider text-white/45 mb-2">Student dashboard</p>
            <h1 className="text-3xl font-medium tracking-tight">{name}</h1>
            <p className="text-sm text-white/50 mt-1">
              Feedback appears only after your lecturer has reviewed, approved and published it.
            </p>
          </div>
          <Link to="/student/submit" className="btn btn-solid px-5 py-2 text-xs uppercase">
            Upload report
          </Link>
        </div>

        {loading && <p className="text-sm text-white/50">Loading submissions...</p>}
        {error && <p className="text-sm text-red-300">{error}</p>}

        {!loading && !error && submissions.length === 0 && (
          <div className="rounded-xl border border-white/10 p-10 text-center space-y-4">
            <h2 className="text-xl">No reports submitted yet</h2>
            <p className="text-sm text-white/55">Upload a PDF or DOCX into your team.</p>
            <Link to="/student/submit" className="btn btn-solid inline-flex px-5">Upload your first report</Link>
          </div>
        )}

        {latest && (
          <div className="grid md:grid-cols-3 gap-4">
            <div className="rounded-xl border border-white/10 p-5">
              <p className="text-xs uppercase tracking-wider text-white/40 mb-2">Latest submission</p>
              <p className="text-lg truncate">{latest.document?.filename || latest.title}</p>
              <p className="text-xs text-white/45 mt-2">{latest.title} · Version {latest.version}</p>
            </div>
            <div className="rounded-xl border border-white/10 p-5 space-y-3">
              <p className="text-xs uppercase tracking-wider text-white/40">Lecturer feedback</p>
              <FeedbackStatusBadge status={latest.feedback_status} />
              <p className="text-xs text-white/55">
                {latest.feedback_status === 'PUBLISHED'
                  ? `${latest.published_findings_count} approved item${latest.published_findings_count === 1 ? '' : 's'} published${formatDate(latest.published_at) ? ` on ${formatDate(latest.published_at)}` : ''}.`
                  : 'Your lecturer has not published feedback for this version yet. Nothing is shown until they do.'}
              </p>
              {latest.feedback_status === 'PUBLISHED' && (
                <Link to="/student/feedback" className="text-xs text-white underline inline-block">View feedback</Link>
              )}
            </div>
            <div className="rounded-xl border border-white/10 p-5">
              <p className="text-xs uppercase tracking-wider text-white/40 mb-2">All versions</p>
              <p className="text-lg">{publishedCount} published · {awaitingCount} awaiting</p>
              {latest.feedback_status === 'PUBLISHED' && latest.review_id > 0 && (
                <Link
                  to={`/student/submit?resubmit=${latest.review_id}`}
                  className="btn btn-ghost mt-3 inline-flex px-4 py-1.5 text-xs"
                >
                  Submit revision as v{latest.version + 1}
                </Link>
              )}
            </div>
          </div>
        )}

        {submissions.length > 0 && (
          <section className="rounded-xl border border-white/10 overflow-hidden">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wider text-white/40 border-b border-white/10">
                <tr>
                  <th className="px-4 py-3">Version</th>
                  <th className="px-4 py-3">File</th>
                  <th className="px-4 py-3">Lecturer feedback</th>
                  <th className="px-4 py-3">Published items</th>
                  <th className="px-4 py-3 text-right">Next step</th>
                </tr>
              </thead>
              <tbody>
                {submissions.map((row) => (
                  <tr key={`${row.review_id}-${row.submission_id ?? ''}-${row.version}-${row.title}`} className="border-b border-white/5 align-top">
                    <td className="px-4 py-3 whitespace-nowrap">
                      <div>v{row.version}</div>
                      {row.is_latest_version ? (
                        <span className="text-[10px] uppercase tracking-wider text-emerald-300/80">Latest</span>
                      ) : (
                        <span className="text-[10px] uppercase tracking-wider text-white/40">
                          Superseded by v{row.superseded_by_version}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="truncate max-w-[18rem]">{row.document?.filename || row.title}</div>
                      <div className="text-xs text-white/40">{row.title}</div>
                    </td>
                    <td className="px-4 py-3">
                      <FeedbackStatusBadge status={row.feedback_status} />
                      {row.feedback_status === 'PUBLISHED' && formatDate(row.published_at) && (
                        <div className="text-[11px] text-white/40 mt-1">on {formatDate(row.published_at)}</div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {row.feedback_status === 'PUBLISHED' ? row.published_findings_count : '—'}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      {row.feedback_status === 'PUBLISHED' ? (
                        <div className="flex justify-end gap-3 text-xs">
                          <Link to="/student/feedback" className="underline">View feedback</Link>
                          {row.is_latest_version && row.review_id > 0 && (
                            <Link to={`/student/submit?resubmit=${row.review_id}`} className="underline">
                              Submit v{row.version + 1}
                            </Link>
                          )}
                        </div>
                      ) : (
                        <span className="text-xs text-white/40">Waiting for lecturer</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </main>
    </div>
  );
}
