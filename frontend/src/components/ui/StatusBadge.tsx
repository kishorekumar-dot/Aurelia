// src/components/ui/StatusBadge.tsx
import React from 'react';
import { CheckCircle2, AlertTriangle, HelpCircle, XCircle, Bot, UserCheck, ShieldCheck, Eye, Clock, Upload } from 'lucide-react';
import type { Authority, FeedbackStatus, FindingStatus } from '../../types';
import { AUTHORITY_PRESENTATION, normalizeAuthority } from '../../types';

interface StatusBadgeProps {
  /** PRD §14 finding status. Unknown values fall back to a neutral badge. */
  status: FindingStatus | 'NEEDS_REVIEW';
  showIcon?: boolean;
  className?: string;
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  status,
  showIcon = true,
  className = ''
}) => {
  const configMap: Record<string, { label: string; bg: string; icon: typeof CheckCircle2 }> = {
    DETECTED: {
      label: 'Detected',
      bg: 'bg-slate-500/10 border-slate-500/30 text-slate-300',
      icon: Eye
    },
    VERIFIED: {
      label: 'Verified',
      bg: 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400',
      icon: CheckCircle2
    },
    SUPPORTED: {
      label: 'Supported',
      bg: 'bg-blue-500/10 border-blue-500/30 text-blue-400',
      icon: ShieldCheck
    },
    INSUFFICIENT: {
      label: 'Insufficient Evidence',
      bg: 'bg-amber-500/10 border-amber-500/30 text-amber-400',
      icon: AlertTriangle
    },
    NEEDS_REVIEW: {
      label: 'Needs Lecturer Review',
      bg: 'bg-amber-500/10 border-amber-500/30 text-amber-400',
      icon: AlertTriangle
    },
    CONTRADICTED: {
      label: 'Contradicted',
      bg: 'bg-rose-500/10 border-rose-500/30 text-rose-400',
      icon: XCircle
    },
    APPROVED: {
      label: 'Lecturer Approved',
      bg: 'bg-emerald-600/20 border-emerald-500/50 text-emerald-300',
      icon: UserCheck
    },
    REJECTED: {
      label: 'Lecturer Rejected',
      bg: 'bg-rose-600/20 border-rose-500/50 text-rose-300',
      icon: XCircle
    },
    MODIFIED: {
      label: 'Lecturer Modified',
      bg: 'bg-purple-500/10 border-purple-500/30 text-purple-400',
      icon: HelpCircle
    },
    FALSE_POSITIVE: {
      label: 'False Positive',
      bg: 'bg-slate-600/20 border-slate-500/40 text-slate-300',
      icon: XCircle
    },
    PUBLISHED: {
      label: 'Published to Student',
      bg: 'bg-emerald-600/20 border-emerald-500/50 text-emerald-300',
      icon: CheckCircle2
    }
  };

  const config = configMap[status] || configMap.NEEDS_REVIEW;
  const IconComponent = config.icon;

  return (
    <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium border backdrop-blur-sm ${config.bg} ${className}`}>
      {showIcon && <IconComponent className="w-3.5 h-3.5 shrink-0" />}
      <span>{config.label}</span>
    </span>
  );
};

const FEEDBACK_STATUS_STYLES: Record<FeedbackStatus, { label: string; bg: string; icon: typeof Bot }> = {
  PUBLISHED: {
    label: 'Published by lecturer',
    bg: 'bg-emerald-950/70 text-emerald-300 border-emerald-500/50',
    icon: CheckCircle2,
  },
  AWAITING_LECTURER: {
    label: 'Awaiting lecturer review',
    bg: 'bg-amber-950/70 text-amber-300 border-amber-500/50',
    icon: Clock,
  },
  SUBMITTED: {
    label: 'Submitted',
    bg: 'bg-white/5 text-white/70 border-white/20',
    icon: Upload,
  },
};

export const FeedbackStatusBadge: React.FC<{
  status?: FeedbackStatus | string | null;
  className?: string;
}> = ({ status, className = '' }) => {
  const style = FEEDBACK_STATUS_STYLES[(status as FeedbackStatus) || 'SUBMITTED'] || FEEDBACK_STATUS_STYLES.SUBMITTED;
  const IconComponent = style.icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-semibold tracking-wide border whitespace-nowrap ${style.bg} ${className}`}
    >
      <IconComponent className="w-3.5 h-3.5 shrink-0" />
      <span>{style.label}</span>
    </span>
  );
};

const AUTHORITY_STYLES: Record<Authority, { bg: string; icon: typeof Bot }> = {
  AUTOMATIC: {
    bg: 'bg-emerald-950/70 text-emerald-300 border-emerald-500/50',
    icon: ShieldCheck,
  },
  QUALIFIED_AI: {
    bg: 'bg-cyan-950/70 text-cyan-300 border-cyan-500/50',
    icon: Bot,
  },
  LECTURER: {
    bg: 'bg-amber-950/70 text-amber-300 border-amber-500/50',
    icon: UserCheck,
  },
};

export const AuthorityBadge: React.FC<{
  authority?: Authority | string | null;
  className?: string;
  showMeaning?: boolean;
}> = ({
  authority,
  className = '',
  showMeaning = false,
}) => {
  const normalized = normalizeAuthority(authority);
  const presentation = AUTHORITY_PRESENTATION[normalized];
  const style = AUTHORITY_STYLES[normalized];
  const IconComponent = style.icon;

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-semibold tracking-wide border whitespace-nowrap ${style.bg} ${className}`}
      title={presentation.meaning}
    >
      <IconComponent className="w-3.5 h-3.5 shrink-0" />
      <span>{presentation.label}</span>
      {showMeaning && (
        <span className="font-normal opacity-80 hidden sm:inline">· {presentation.meaning}</span>
      )}
    </span>
  );
};
