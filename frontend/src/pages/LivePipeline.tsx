import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { api } from '../services/api';

const DONE = new Set(['COMPLETED', 'LECTURER_REVIEW', 'PUBLISHED', 'ANALYSIS_COMPLETE']);

export default function LivePipeline() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [status, setStatus] = useState('ANALYZING');
  const [stage, setStage] = useState('Reading the uploaded document');
  const [failed, setFailed] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (!id) return;

    const poll = async () => {
      try {
        const data = await api.getReviewEvents(id);
        const next = String(data.status || '').toUpperCase();
        setStatus(next);
        setStage(data.current_stage ? String(data.current_stage).replace(/_/g, ' ') : 'Reading the uploaded document');
        if (DONE.has(next)) {
          if (pollRef.current) clearInterval(pollRef.current);
          navigate(`/reviews/${id}`, { replace: true });
        } else if (next === 'FAILED') {
          setFailed(true);
          if (pollRef.current) clearInterval(pollRef.current);
        }
      } catch {
        setFailed(true);
      }
    };

    void poll();
    pollRef.current = setInterval(() => { void poll(); }, 2000);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [id, navigate]);

  return (
    <div className="min-h-screen bg-black text-white font-sans">
      <AureliaHeader />
      <main className="max-w-xl mx-auto px-6 pt-32 pb-16 space-y-6">
        <h1 className="text-3xl font-medium">Evaluating the document</h1>
        <p className="text-sm text-white/60">
          Aurelia is reading the uploaded report and preparing the interpretation and findings for you.
        </p>
        <div className="rounded-xl border border-white/10 p-5 space-y-3">
          <p className="text-xs uppercase tracking-wider text-white/45">Status</p>
          <p className="text-sm">{failed ? 'Evaluation stopped' : status === 'ANALYZING' ? 'In progress' : status}</p>
          <p className="text-xs text-white/45">{failed ? 'The document could not be evaluated. Return to the team and try again.' : stage}</p>
        </div>
        {failed && (
          <button type="button" className="btn btn-solid px-4 text-xs" onClick={() => navigate('/dashboard')}>
            Back to classes
          </button>
        )}
      </main>
    </div>
  );
}
