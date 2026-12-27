import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { api } from '../services/api';
import { getAuthUser } from '../utils/auth';

interface HistoryRow {
  review_id: number;
  version: number;
  title: string;
  status: string;
  is_published: boolean;
  created_at?: string | null;
  document?: { filename: string } | null;
}

export default function StudentHistory() {
  const [rows, setRows] = useState<HistoryRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const studentId = getAuthUser()?.id;
    if (!studentId) {
      setLoading(false);
      setError('Please sign in again.');
      return;
    }
    api.getStudentSubmissions(Number(studentId))
      .then((data) => setRows([...(data.submissions || [])].reverse()))
      .catch((err: unknown) => setError(err instanceof Error ? err.message : 'Could not load history.'))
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
          <span className="text-white">History</span>
        </div>
        <div className="flex items-end justify-between gap-4">
          <h1 className="text-3xl font-medium tracking-tight">Submission history</h1>
          <Link to="/student/submit" className="btn btn-solid px-4 py-2 text-xs uppercase">Upload new version</Link>
        </div>
        {loading && <p className="text-sm text-white/50">Loading history...</p>}
        {error && <p className="text-sm text-red-300">{error}</p>}
        {!loading && rows.length === 0 && (
          <div className="rounded-xl border border-white/10 p-10 text-center text-sm text-white/55">
            No submissions yet.
          </div>
        )}
        <div className="space-y-4">
          {rows.map((row) => (
            <article key={`${row.review_id}-${row.version}-${row.document?.filename || row.title}`} className="rounded-xl border border-white/10 p-5">
              <div className="flex items-center justify-between gap-3">
                <h2 className="text-lg">Version {row.version}</h2>
                <span className="text-xs text-white/45">{row.created_at ? new Date(row.created_at).toLocaleString() : ''}</span>
              </div>
              <p className="text-sm text-white/70 mt-2">{row.document?.filename || row.title}</p>
              <p className="text-xs text-white/45 mt-1">{row.status.replaceAll('_', ' ')} · {row.is_published ? 'Feedback published' : 'Awaiting lecturer publication'}</p>
            </article>
          ))}
        </div>
      </main>
    </div>
  );
}
