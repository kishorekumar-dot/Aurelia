import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { api } from '../services/api';
import type { Review } from '../types';

function scoreLabel(value: number | null | undefined): string {
  return value == null ? '—' : String(Math.round(value));
}

export default function History() {
  const [reviews, setReviews] = useState<Review[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => {
    let cancelled = false;
    api.getReviews(200, 0)
      .then((data) => {
        if (!cancelled) setReviews(data || []);
      })
      .catch(() => {
        if (!cancelled) setError('Could not load evaluation history.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, []);

  const filtered = reviews.filter((review) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return `${review.title || ''} ${review.student_name || ''}`.toLowerCase().includes(q);
  });

  return (
    <div className="min-h-screen bg-black text-white font-sans">
      <AureliaHeader />
      <main className="max-w-5xl mx-auto px-6 pt-24 pb-16 space-y-6">
        <div>
          <h1 className="text-3xl font-medium">History</h1>
          <p className="text-sm text-white/55 mt-2">Open a finished evaluation to review the document interpretation and findings.</p>
        </div>

        <input
          type="text"
          placeholder="Search by title or student"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="w-full sm:w-80 h-10 px-3 rounded-md bg-white/[0.04] border border-white/15 text-sm"
        />

        {error && <div className="text-sm text-red-300">{error}</div>}

        {loading ? (
          <p className="text-sm text-white/50">Loading evaluations...</p>
        ) : filtered.length === 0 ? (
          <p className="text-sm text-white/50">No evaluations yet.</p>
        ) : (
          <div className="space-y-3">
            {filtered.map((review) => (
              <Link
                key={review.id}
                to={`/reviews/${review.id}`}
                className="block rounded-xl border border-white/10 px-5 py-4 hover:border-white/30"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="text-base">{review.title || 'Untitled report'}</h2>
                    <p className="text-xs text-white/45 mt-1">
                      {review.student_name || 'Student'}
                      {review.created_at ? ` · ${new Date(review.created_at).toLocaleDateString('en-GB')}` : ''}
                      {review.status ? ` · ${review.status.replaceAll('_', ' ').toLowerCase()}` : ''}
                    </p>
                  </div>
                  <div className="text-xs text-white/55">
                    {review.format_score != null || review.content_score != null
                      ? `Format ${scoreLabel(review.format_score)} · Content ${scoreLabel(review.content_score)} · `
                      : ''}
                    Findings {review.findings_count ?? review.finding_count ?? 0}
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
