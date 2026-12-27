import React from 'react';
import { FileText, Hash, MapPin, ShieldAlert, ShieldCheck } from 'lucide-react';
import type { SdtLocation } from '../../types';

/** Placeholders such as "location_unavailable" are stored in place of a page number. */
function pageNumber(...candidates: unknown[]): number | null {
  for (const value of candidates) {
    const n = typeof value === 'number' ? value : typeof value === 'string' && /^\d+$/.test(value) ? Number(value) : NaN;
    if (Number.isFinite(n) && n > 0) return n;
  }
  return null;
}

/** Merge a finding/evidence location: explicit fields win over the raw `location` blob. */
export function resolveLocation(item: SdtLocation & { location?: unknown; location_page?: number | null; location_section?: string | null }): SdtLocation {
  const raw = (item.location && typeof item.location === 'object' ? item.location : {}) as SdtLocation;
  const rawSection = typeof item.location === 'string' && item.location !== 'location_unavailable' ? item.location : null;
  return {
    page: pageNumber(item.page, item.location_page, raw.page),
    section: item.section ?? item.location_section ?? raw.section ?? rawSection,
    node_id: item.node_id ?? raw.node_id ?? null,
    char_start: item.char_start ?? raw.char_start ?? null,
    char_end: item.char_end ?? raw.char_end ?? null,
    bounding_box: item.bounding_box ?? raw.bounding_box ?? null,
    span_verified: item.span_verified ?? raw.span_verified ?? null,
  };
}

export function hasLocation(loc: SdtLocation): boolean {
  return Boolean(loc.page || loc.section || loc.node_id || loc.char_start != null);
}

const chip = 'inline-flex items-center gap-1 px-2 py-0.5 rounded border text-[11px] font-mono whitespace-nowrap';

export const EvidenceLocation: React.FC<{ location: SdtLocation; className?: string; showSpan?: boolean }> = ({
  location,
  className = '',
  showSpan = true,
}) => {
  if (!hasLocation(location)) {
    return (
      <span className={`${chip} border-white/10 text-white/40 ${className}`}>
        <MapPin className="w-3 h-3" /> Location not recorded
      </span>
    );
  }
  return (
    <div className={`flex flex-wrap items-center gap-1.5 ${className}`}>
      <span className={`${chip} border-sky-400/40 bg-sky-400/10 text-sky-200`}>
        <FileText className="w-3 h-3" />
        {location.page ? `Page ${location.page}` : 'Page unknown'}
      </span>
      {location.section && (
        <span className={`${chip} border-white/15 text-white/75 max-w-[22rem] overflow-hidden text-ellipsis`} title={location.section}>
          <MapPin className="w-3 h-3 shrink-0" />
          <span className="truncate">{location.section}</span>
        </span>
      )}
      {location.node_id && (
        <span className={`${chip} border-white/10 text-white/55`} title="Structured Document Tree node">
          <Hash className="w-3 h-3" />
          {location.node_id}
        </span>
      )}
      {location.char_start != null && location.char_end != null && (
        <span className={`${chip} border-white/10 text-white/45`} title="Character offsets in the extracted document text">
          chars {location.char_start}–{location.char_end}
        </span>
      )}
      {showSpan && location.span_verified === true && (
        <span className={`${chip} border-emerald-400/40 text-emerald-300`} title="Quoted text was confirmed at this location">
          <ShieldCheck className="w-3 h-3" /> Quote verified
        </span>
      )}
      {showSpan && location.span_verified === false && (
        <span className={`${chip} border-rose-400/50 text-rose-300`} title="Quoted text was not found at the claimed location">
          <ShieldAlert className="w-3 h-3" /> Quote not found
        </span>
      )}
    </div>
  );
};
