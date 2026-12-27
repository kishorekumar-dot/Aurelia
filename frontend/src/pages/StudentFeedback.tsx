import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { FeedbackStatusBadge } from '../components/ui/StatusBadge';
import { api } from '../services/api';
import type { StudentAwaitingFeedback, StudentFeedbackItem, StudentPublishedFeedback } from '../types';
import { getAuthUser } from '../utils/auth';

function formatDateTime(value?: string | null): string {
  if (!value) return 'date unavailable';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function locationText(item: StudentFeedbackItem): string | null {
  const parts = [
    item.location_page ? `page ${item.location_page}` : null,
    item.location_section || null,
  ].filter(Boolean);
  if (parts.length) return parts.join(' · ');
  return typeof item.location === 'string' && item.location !== 'location_unavailable' ? item.location : null;
}

export default function StudentFeedback() {
  const [feedback, setFeedback] = useState<StudentPublishedFeedback[]>([]);
  const [awaiting, setAwaiting] = useState<StudentAwaitingFeedback[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const studentId = getAuthUser()?.id;
    if (!studentId) {
      setLoading(false);
      setError('Please sign in again.');
      return;
    }
    api.getStudentFeedback(Number(studentId))
      .then((data) => {
        setFeedback(data.feedback || []);
        setAwaiting(data.awaiting || []);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Could not load feedback.'))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      <div className="grain" aria-hidden="true" />
      <AureliaHeader />
      <main className="flex-1 max-w-4xl w-full mx-auto px-6 pt-24 pb-20 space-y-8 relative z-10">
        <div className="flex items-center gap-2 text-xs text-white/45">
          <Link to="/student" className="hover:text-white">← Dashboard</Link>
          <span>/</span>
          <span className="text-white">Feedback</span>
        </div>
        <div>
          <h1 className="text-3xl font-medium tracking-tight">Lecturer feedback</h1>
          <p className="text-sm text-white/55 mt-2">
            Every item below was reviewed and approved by your lecturer before being published.
            Automated analysis is never shown to you directly.
          </p>
        </div>

        {loading && <p className="text-sm text-white/50">Loading feedback...</p>}
        {error && <p className="text-sm text-red-300">{error}</p>}

        {!loading && !error && awaiting.length > 0 && (
          <section className="rounded-xl border border-amber-500/30 bg-amber-500/[0.04] p-5 space-y-3">
            <h2 className="text-sm font-medium text-amber-200">Awaiting your lecturer</h2>
            <ul className="space-y-2">
              {awaiting.map((item) => (
                <li key={item.review_id} className="flex flex-wrap items-center justify-between gap-3 text-sm">
                  <span>
                    {item.title} · Version {item.version}
                    {item.submitted_at && (
                      <span className="text-xs text-white/40"> · submitted {formatDateTime(item.submitted_at)}</span>
                    )}
                  </span>
                  <FeedbackStatusBadge status={item.feedback_status} />
                </li>
              ))}
            </ul>
            <p className="text-xs text-white/50">Feedback for these versions will appear here once your lecturer publishes it.</p>
          </section>
        )}

        {!loading && !error && feedback.length === 0 && (
          <div className="rounded-xl border border-white/10 p-10 text-center">
            <h2 className="text-xl mb-2">No published feedback yet</h2>
            <p className="text-sm text-white/55">Your lecturer must approve and publish comments before they appear here.</p>
          </div>
        )}

        {feedback.map((review) => (
          <section key={review.review_id} className="rounded-xl border border-white/10 p-6 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-xl">{review.title}</h2>
                <p className="text-xs text-white/45 mt-1">
                  Version {review.version} · published {formatDateTime(review.published_at)}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <FeedbackStatusBadge status={review.feedback_status} />
                {review.is_latest_version ? (
                  <span className="text-[10px] uppercase tracking-wider px-2 py-1 rounded border border-white/15 text-white/70">
                    Latest version
                  </span>
                ) : (
                  <span className="text-[10px] uppercase tracking-wider px-2 py-1 rounded border border-white/10 text-white/40">
                    Earlier version · superseded by v{review.superseded_by_version}
                  </span>
                )}
              </div>
            </div>

            {review.lecturer_notes && (
              <div className="rounded-lg border border-white/10 bg-white/[0.03] p-4">
                <p className="text-[10px] uppercase tracking-wider text-white/40 mb-1">Lecturer's note</p>
                <p className="text-sm text-white/80 whitespace-pre-line">{review.lecturer_notes}</p>
              </div>
            )}

            {review.items.length === 0 ? (
              <p className="text-sm text-white/50">Your lecturer published this review without correction items.</p>
            ) : (
              <ul className="space-y-3">
                {review.items.map((item, index) => {
                  const where = locationText(item);
                  return (
                    <li key={`${review.review_id}-${index}`} className="rounded-lg border border-white/10 p-4">
                      <p className="text-xs uppercase tracking-wider text-white/40 mb-1">
                        {item.category} · {item.severity}{where ? ` · ${where}` : ''}
                      </p>
                      <p className="text-sm">{item.issue}</p>
                      {item.recommendation && <p className="text-xs text-white/60 mt-2">{item.recommendation}</p>}
                    </li>
                  );
                })}
              </ul>
            )}

            {review.is_latest_version && (
              <div className="pt-2">
                <Link to={`/student/submit?resubmit=${review.review_id}`} className="btn btn-ghost inline-flex px-4 py-1.5 text-xs">
                  Submit corrected report as v{review.version + 1}
                </Link>
              </div>
            )}
          </section>
        ))}
      </main>
    </div>
  );
}
