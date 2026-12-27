// src/components/ui/FindingCard.tsx
import React from 'react';
import type { Finding } from '../../types';
import { AUTHORITY_PRESENTATION, normalizeAuthority } from '../../types';
import { StatusBadge, AuthorityBadge } from './StatusBadge';
import { FileText, ArrowRight, Shield } from 'lucide-react';

interface FindingCardProps {
  finding: Finding;
  onSelect?: (finding: Finding) => void;
  isCompact?: boolean;
}

/** Read a page/section out of the location shape the API may return. */
function readLocation(location: Finding['location']): { page?: number; section?: string } {
  if (!location || typeof location === 'string') return {};
  const page = (location as { page?: number }).page;
  const section = (location as { section?: string }).section;
  return {
    page: typeof page === 'number' ? page : undefined,
    section: typeof section === 'string' ? section : undefined,
  };
}

const AUTHORITY_BORDER: Record<string, string> = {
  AUTOMATIC: 'border-l-emerald-500',
  QUALIFIED_AI: 'border-l-cyan-400',
  LECTURER: 'border-l-amber-400',
};

const AUTHORITY_BANNER: Record<string, string> = {
  AUTOMATIC: 'bg-emerald-950/40 border-emerald-800/50 text-emerald-200',
  QUALIFIED_AI: 'bg-cyan-950/40 border-cyan-800/50 text-cyan-200',
  LECTURER: 'bg-amber-950/40 border-amber-800/50 text-amber-200',
};

export const FindingCard: React.FC<FindingCardProps> = ({
  finding,
  onSelect,
  isCompact = false
}) => {
  const authority = normalizeAuthority(finding.authority);
  const presentation = AUTHORITY_PRESENTATION[authority];
  const { page, section } = readLocation(finding.location);
  const ruleText = finding.recommendation;

  return (
    <div 
      className={`group relative rounded-xl bg-slate-900/70 border border-slate-800/80 hover:border-blue-500/40 p-5 transition-all duration-300 hover:shadow-xl hover:shadow-blue-500/5 hover:-translate-y-0.5 border-l-4 ${AUTHORITY_BORDER[authority]}`}
    >
      <div className={`mb-3 px-3 py-2 rounded-lg border text-xs ${AUTHORITY_BANNER[authority]}`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <AuthorityBadge authority={authority} />
          <span className="font-medium">{presentation.meaning}</span>
        </div>
      </div>

      {/* Top Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div className="flex items-center gap-2">
          <span className="text-xs font-mono px-2 py-0.5 rounded bg-slate-800 text-blue-400 font-semibold border border-slate-700">
            {finding.category}
          </span>
          <span className="text-[10px] font-mono uppercase tracking-wide px-2 py-0.5 rounded border border-slate-700 text-slate-300">
            {finding.severity}
          </span>
          {(page || section) && (
            <span className="text-xs text-slate-400 flex items-center gap-1">
              <FileText className="w-3 h-3 text-slate-500" />
              {section}{section && page ? ' · ' : ''}{page ? `Page ${page}` : ''}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={finding.status} />
        </div>
      </div>

      {/* Claim Headline */}
      <h4 className="text-slate-100 font-semibold text-base mb-2 group-hover:text-blue-300 transition-colors">
        {finding.claim}
      </h4>

      {/* Policy Reference & Evidence Snippet */}
      {!isCompact && (
        <div className="mt-3 space-y-2">
          {(finding.policy_id || ruleText) && (
            <div className="flex items-start gap-2 text-xs text-slate-400 bg-slate-950/60 p-2.5 rounded-lg border border-slate-800">
              <Shield className="w-4 h-4 text-purple-400 shrink-0 mt-0.5" />
              <div>
                {finding.policy_id && <span className="font-semibold text-slate-300 mr-1.5">{finding.policy_id}:</span>}
                <span>{ruleText ?? 'Academic standard compliance'}</span>
              </div>
            </div>
          )}

          {finding.evidence && finding.evidence.length > 0 && (
            <div className="text-xs text-slate-300 bg-blue-950/20 border border-blue-900/30 p-2.5 rounded-lg">
              <span className="font-semibold text-blue-400 block mb-1">Evidence Detected:</span>
              <p className="text-slate-300 font-mono text-[11px] leading-relaxed">
                "{finding.evidence[0].observation ?? finding.evidence[0].quote ?? ''}"
              </p>
            </div>
          )}

          {finding.reason && (
            <div className="text-[11px] text-slate-400 bg-slate-950/60 border border-slate-800/80 px-2.5 py-1.5 rounded-lg flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 truncate">
                <span className="font-semibold text-slate-300">Class:</span>
                <span className="font-mono text-purple-300 truncate">{String(finding.reason.claim_class || 'EMPIRICAL')}</span>
                {finding.reason.escalation_reason && (
                  <span className="text-slate-500 hidden sm:inline">· {String(finding.reason.escalation_reason)}</span>
                )}
              </div>
              {finding.reason.deterministic ? (
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-emerald-950/60 text-emerald-400 border border-emerald-800/40 shrink-0">Deterministic</span>
              ) : (
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-amber-950/60 text-amber-400 border border-amber-800/40 shrink-0">Probabilistic</span>
              )}
            </div>
          )}
        </div>
      )}

      {/* Action Footer */}
      {onSelect && (
        <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between">
          <span className="text-xs text-slate-400">
            {finding.evidence ? `${finding.evidence.length} evidence node(s)` : 'Traceable finding'}
          </span>
          <button
            onClick={() => onSelect(finding)}
            className="inline-flex items-center gap-1 text-xs font-semibold text-blue-400 hover:text-blue-300 transition-colors group-hover:translate-x-1 duration-200"
          >
            <span>View Evidence & Policy</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
    </div>
  );
};
