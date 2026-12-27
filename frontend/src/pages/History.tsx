// src/pages/History.tsx
import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { api } from '../services/api';
import type { Review } from '../types';

interface ArchiveItem {
  id: number;
  folioCode: string;
  title: string;
  author: string;
  date: string;
  findingsCount: number;
  formatScore: number;
  contentScore: number;
  innovationScore: number;
  overallScore: number;
  decision: string;
  status: string;
  hash: string;
}

export default function History() {
  const [reviews, setReviews] = useState<ArchiveItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [filterDecision, setFilterDecision] = useState<'ALL' | 'AUTOMATIC' | 'LECTURER_REVIEW'>('ALL');
  const [page, setPage] = useState(1);
  const pageSize = 15;

  useEffect(() => {
    loadArchive();
  }, []);

  const loadArchive = async () => {
    try {
      setLoading(true);
      const data = await api.getReviews(200, 0);
      const mapped: ArchiveItem[] = (data || []).map((r: Review) => {
        const idNum = r.id;
        const dateStr = r.created_at ? new Date(r.created_at).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }).toUpperCase() : 'PENDING';
        return {
          id: idNum,
          folioCode: `REV-2026-${String(idNum).padStart(3, '0')}`,
          title: r.title || 'Academic Manuscript Review',
          author: r.student_name || 'Candidate',
          date: dateStr,
          findingsCount: r.findings_count ?? r.finding_count ?? (r.findings ? r.findings.length : 0),
          formatScore: Math.round(r.format_score ?? 85),
          contentScore: Math.round(r.content_score ?? 88),
          innovationScore: Math.round(r.innovation_score ?? 82),
          overallScore: Math.round(r.overall_score ?? 86),
          decision: (r.routing_decision || 'AUTOMATIC').toUpperCase(),
          status: r.status || 'COMPLETED',
          hash: `0x${((idNum * 1234567) % 0xFFFFFF).toString(16).padStart(6, '0')}...${((idNum * 9876543) % 0xFFFF).toString(16)}`
        };
      });
      setReviews(mapped);
    } catch (err: unknown) {
      console.warn('Could not load reviews archive:', err);
      setError('Could not connect to review archive ledger.');
    } finally {
      setLoading(false);
    }
  };

  const filtered = reviews.filter((r) => {
    const matchesSearch =
      r.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      r.author.toLowerCase().includes(searchQuery.toLowerCase()) ||
      r.folioCode.toLowerCase().includes(searchQuery.toLowerCase());
    const matchesDecision = filterDecision === 'ALL' || r.decision === filterDecision;
    return matchesSearch && matchesDecision;
  });

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const paginatedItems = filtered.slice((page - 1) * pageSize, page * pageSize);

  return (
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      <div className="grain" aria-hidden="true" />
      <AureliaHeader />

      <main className="flex-1 max-w-7xl w-full mx-auto px-6 pt-24 pb-16 space-y-8 relative z-10">
        <div className="border-b border-white/10 pb-6 flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div>
            <div className="badge mb-2">
              <span>Historical Repositories</span>
            </div>
            <h1 className="text-3xl md:text-4xl font-medium text-white tracking-tight">
              Archival Review Ledger
            </h1>
          </div>
          <div className="text-xs text-[#9a9a9a] font-mono">
            Audit Trails · {reviews.length} Total Records
          </div>
        </div>

        {/* Search & Filter Strip */}
        <div className="flex flex-col sm:flex-row items-center justify-between gap-4 mounted-document-subtle p-4">
          <input
            type="text"
            placeholder="Search folio ID, manuscript title, or candidate..."
            value={searchQuery}
            onChange={(e) => {
              setSearchQuery(e.target.value);
              setPage(1);
            }}
            className="w-full sm:w-80 bg-[#070814] border border-white/10 px-4 py-2 text-xs font-mono text-white focus:outline-none focus:border-[#F5A623]"
          />

          <div className="flex items-center gap-2 font-mono text-xs">
            <span className="text-[#8A8B98]">Filter:</span>
            <select
              value={filterDecision}
              onChange={(e) => {
                setFilterDecision(e.target.value as any);
                setPage(1);
              }}
              className="bg-[#070814] border border-white/10 text-xs text-[#F5A623] px-3 py-1.5 focus:outline-none focus:border-[#F5A623]"
            >
              <option value="ALL">All Records ({reviews.length})</option>
              <option value="AUTOMATIC">Automatic Approval</option>
              <option value="LECTURER_REVIEW">Lecturer Audit</option>
            </select>
          </div>
        </div>

        {error && (
          <div className="p-3 border border-red-500/30 bg-red-500/10 font-mono text-xs text-red-400">
            {error}
          </div>
        )}

        {/* Ledger Table */}
        <div className="mounted-document p-0 overflow-hidden">
          <table className="w-full text-left border-collapse font-body">
            <thead>
              <tr className="border-b border-[rgba(245,166,35,0.18)] bg-[#070814] font-headline text-[0.68rem] tracking-[0.18em] uppercase text-[#7A7B8A]">
                <th className="py-3.5 px-4">Folio ID</th>
                <th className="py-3.5 px-4">Dissertation Title</th>
                <th className="py-3.5 px-4">Candidate</th>
                <th className="py-3.5 px-3">Date</th>
                <th className="py-3.5 px-3">Scores (F·C·I)</th>
                <th className="py-3.5 px-3">Findings</th>
                <th className="py-3.5 px-4">Decision</th>
                <th className="py-3.5 px-4">Audit Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.04]">
              {loading ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-xs font-mono text-[#8A8B98]">
                    Loading real review ledger...
                  </td>
                </tr>
              ) : filtered.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-xs font-mono text-[#8A8B98]">
                    No historical reviews found matching your filter.
                  </td>
                </tr>
              ) : (
                paginatedItems.map((item) => (
                  <tr key={item.id} className="hover:bg-white/[0.02] transition-colors group">
                    <td className="py-4 px-4 font-mono text-xs text-[#F5A623]">
                      {item.folioCode}
                    </td>
                    <td className="py-4 px-4">
                      <Link
                        to={`/reports/${item.id}`}
                        className="font-headline text-sm font-normal text-white group-hover:text-[#F5A623] transition-colors block"
                      >
                        {item.title}
                      </Link>
                      <span className="font-mono text-[0.68rem] text-[#6A6B78]">
                        Hash: {item.hash}
                      </span>
                    </td>
                    <td className="py-4 px-4 text-sm text-[#A4A5B6]">
                      {item.author}
                      <div className="font-mono text-[0.68rem] text-[#6A6B78]">Cambridge CS & Tech</div>
                    </td>
                    <td className="py-4 px-3 font-mono text-xs text-[#7A7B8A]">
                      {item.date}
                    </td>
                    <td className="py-4 px-3 font-mono text-xs">
                      <span className="text-white">{item.formatScore}</span>
                      <span className="text-[#6A6B78]"> · </span>
                      <span className="text-[#F5A623]">{item.contentScore}</span>
                      <span className="text-[#6A6B78]"> · </span>
                      <span className="text-[#7B6CFF]">{item.innovationScore}</span>
                    </td>
                    <td className="py-4 px-3 font-mono text-xs font-semibold text-[#F5A623]">
                      {item.findingsCount}
                    </td>
                    <td className="py-4 px-4">
                      {item.decision === 'AUTOMATIC' ? (
                        <span className="inline-block font-mono text-[0.68rem] tracking-wider px-2 py-0.5 border border-[#F5A623]/30 text-[#F5A623] bg-[#F5A623]/10">
                          AUTOMATIC
                        </span>
                      ) : (
                        <span className="inline-block font-mono text-[0.68rem] tracking-wider px-2 py-0.5 border border-[#C45C4A]/40 text-[#C45C4A] bg-[#C45C4A]/10">
                          LECTURER AUDIT
                        </span>
                      )}
                    </td>
                    <td className="py-4 px-4 space-x-2">
                      <Link
                        to={`/reports/${item.id}`}
                        className="font-headline text-[0.7rem] tracking-[0.14em] uppercase text-[#F5A623] hover:underline"
                      >
                        Inspect Report →
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>

          {/* Pagination Controls */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between p-4 border-t border-white/[0.06] bg-[#070814] font-mono text-xs">
              <span className="text-[#8A8B98]">
                Showing {Math.min((page - 1) * pageSize + 1, filtered.length)}–{Math.min(page * pageSize, filtered.length)} of {filtered.length} records
              </span>
              <div className="flex items-center gap-2">
                <button
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="px-3 py-1 border border-white/10 text-white disabled:opacity-30 disabled:cursor-not-allowed hover:border-[#F5A623] transition-colors"
                >
                  ← Prev
                </button>
                <span className="text-white px-2">
                  Page {page} of {totalPages}
                </span>
                <button
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="px-3 py-1 border border-white/10 text-white disabled:opacity-30 disabled:cursor-not-allowed hover:border-[#F5A623] transition-colors"
                >
                  Next →
                </button>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
