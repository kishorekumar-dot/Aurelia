// src/pages/AdminDashboard.tsx
import { useState, useEffect } from 'react';
import { AureliaHeader } from '../components/AureliaHeader';
import { api } from '../services/api';

interface Application {
  id: number;
  username: string;
  email: string;
  role: string;
  full_name?: string;
  department?: string;
  institution_id?: number;
  institution_name?: string;
  approval_status: string;
  approval_reason?: string;
  applied_at?: string;
  decided_at?: string;
  decided_by_name?: string;
}

interface AuditLog {
  id: number;
  actor_name: string;
  actor_email: string;
  action: string;
  target_name?: string;
  details?: Record<string, unknown>;
  created_at: string;
}

interface Institution {
  id: number;
  name: string;
  code: string;
  domain?: string;
  member_count: number;
  group_count: number;
  created_at: string;
}

interface Invitation {
  id: number;
  institution_id: number;
  institution_name: string;
  group_id?: number;
  group_name?: string;
  role: string;
  max_uses: number;
  used_count: number;
  is_revoked: boolean;
  is_expired: boolean;
  expires_at: string;
  created_at: string;
  created_by_name: string;
}

export default function AdminDashboard() {
  const [activeTab, setActiveTab] = useState<'APPLICATIONS' | 'INSTITUTIONS' | 'INVITATIONS' | 'AUDIT'>('APPLICATIONS');
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'PENDING' | 'APPROVED' | 'REJECTED'>('PENDING');
  const [searchQuery, setSearchQuery] = useState('');
  
  const [applications, setApplications] = useState<Application[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [institutions, setInstitutions] = useState<Institution[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [stats, setStats] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);

  // Reject Modal state
  const [rejectingApp, setRejectingApp] = useState<Application | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [actionLoading, setActionLoading] = useState(false);
  const [bannerNotice, setBannerNotice] = useState<string | null>(null);

  // New Institution Modal state
  const [isInstModalOpen, setIsInstModalOpen] = useState(false);
  const [newInstName, setNewInstName] = useState('');
  const [newInstCode, setNewInstCode] = useState('');
  const [newInstDomain, setNewInstDomain] = useState('');

  // New Invitation Modal state
  const [isInviteModalOpen, setIsInviteModalOpen] = useState(false);
  const [inviteUses, setInviteUses] = useState(5);
  const [inviteDays, setInviteDays] = useState(7);
  const [createdInviteUrl, setCreatedInviteUrl] = useState<string | null>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      const [apps, st, logs, insts, invites] = await Promise.all([
        api.getAdminApplications(statusFilter, searchQuery),
        api.getAdminStats(),
        api.getAdminAuditLogs(30),
        api.getAdminInstitutions(),
        api.getInvitations(),
      ]);
      setApplications(apps);
      setStats(st);
      setAuditLogs(logs);
      setInstitutions(insts);
      setInvitations(invites);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [statusFilter, searchQuery]);

  const handleApprove = async (user: Application) => {
    setActionLoading(true);
    try {
      await api.approveLecturerApplication(user.id);
      setBannerNotice(`Lecturer "${user.full_name || user.username}" approved successfully.`);
      setTimeout(() => setBannerNotice(null), 4000);
      await loadData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Approval failed';
      alert(msg);
    } finally {
      setActionLoading(false);
    }
  };

  const handleConfirmReject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rejectingApp) return;
    setActionLoading(true);
    try {
      await api.rejectLecturerApplication(rejectingApp.id, rejectReason);
      setBannerNotice(`Lecturer application for "${rejectingApp.full_name || rejectingApp.username}" rejected.`);
      setTimeout(() => setBannerNotice(null), 4000);
      setRejectingApp(null);
      setRejectReason('');
      await loadData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Rejection failed';
      alert(msg);
    } finally {
      setActionLoading(false);
    }
  };

  const handleCreateInstitution = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newInstName.trim() || !newInstCode.trim()) return;
    setActionLoading(true);
    try {
      await api.createAdminInstitution({
        name: newInstName.trim(),
        code: newInstCode.trim().toUpperCase(),
        domain: newInstDomain.trim() || undefined,
      });
      setIsInstModalOpen(false);
      setNewInstName('');
      setNewInstCode('');
      setNewInstDomain('');
      setBannerNotice(`Institution created successfully.`);
      setTimeout(() => setBannerNotice(null), 4000);
      await loadData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Institution creation failed';
      alert(msg);
    } finally {
      setActionLoading(false);
    }
  };

  const handleCreateInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionLoading(true);
    try {
      const res = await api.createInvitation({
        max_uses: inviteUses,
        valid_days: inviteDays,
      });
      const fullUrl = `${window.location.origin}${res.invitation_url}`;
      setCreatedInviteUrl(fullUrl);
      await loadData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to generate invitation';
      alert(msg);
    } finally {
      setActionLoading(false);
    }
  };

  const handleRevokeInvite = async (inviteId: number) => {
    if (!confirm('Are you sure you want to revoke this invitation link?')) return;
    try {
      await api.revokeInvitation(inviteId);
      await loadData();
    } catch (e) {
      console.error(e);
    }
  };

  return (
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      <div className="grain" aria-hidden="true" />
      <AureliaHeader />

      <main className="flex-1 max-w-7xl w-full mx-auto px-6 pt-24 pb-16 space-y-8 relative z-10">
        
        {/* Top Header */}
        <div className="border-b border-white/10 pb-6 flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div>
            <div className="badge mb-2">
              <span className="text-[#6EC8FF]">System Administration</span>
            </div>
            <h1 className="text-3xl md:text-4xl font-medium text-white tracking-tight">
              Administrative Control Desk
            </h1>
            <p className="text-xs text-[#8A8B98] mt-1 font-mono">
              Faculty Access Control · College Enrollment · Multi-Tenant Governance
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => { setCreatedInviteUrl(null); setIsInviteModalOpen(true); }}
              className="btn btn-ghost text-xs px-4 py-2 cursor-pointer"
            >
              + Issue Student Invite
            </button>
            <button
              onClick={() => setIsInstModalOpen(true)}
              className="btn btn-solid text-xs px-5 py-2 font-medium cursor-pointer"
            >
              + Add Institution
            </button>
          </div>
        </div>

        {bannerNotice && (
          <div className="p-4 bg-[#22C55E]/10 border border-[#22C55E]/40 font-mono text-xs text-[#22C55E] flex items-center justify-between">
            <span>✓ {bannerNotice}</span>
            <button onClick={() => setBannerNotice(null)} className="text-[#22C55E] hover:underline">Dismiss</button>
          </div>
        )}

        {/* Platform Stat Bar */}
        <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
          {[
            { label: 'Pending Lecturers', val: stats.pending_lecturers ?? 0, color: 'text-[#F5A623]' },
            { label: 'Approved Faculty', val: stats.approved_lecturers ?? 0, color: 'text-[#22C55E]' },
            { label: 'Rejected Accounts', val: stats.rejected_lecturers ?? 0, color: 'text-[#EF4444]' },
            { label: 'Enrolled Students', val: stats.total_students ?? 0, color: 'text-white' },
            { label: 'Project Groups', val: stats.total_groups ?? 0, color: 'text-[#7B6CFF]' },
            { label: 'Institutions', val: stats.total_institutions ?? 0, color: 'text-[#6EC8FF]' },
            { label: 'Total Manuscripts', val: stats.total_reviews ?? 0, color: 'text-[#A4A5B6]' },
          ].map(s => (
            <div key={s.label} className="mounted-document p-3 space-y-1">
              <span className="font-headline text-[0.62rem] tracking-[0.16em] text-[#8A8B98] uppercase block truncate">{s.label}</span>
              <div className={`font-headline text-2xl font-light ${s.color}`}>{String(s.val).padStart(2, '0')}</div>
            </div>
          ))}
        </div>

        {/* Navigation Tabs */}
        <div className="flex border-b border-white/10 gap-8 font-headline text-xs tracking-[0.18em] uppercase">
          {[
            { id: 'APPLICATIONS', label: `Lecturer Applications (${stats.pending_lecturers ?? 0} Pending)` },
            { id: 'INSTITUTIONS', label: `Institutions (${institutions.length})` },
            { id: 'INVITATIONS', label: `Student Invitations (${invitations.length})` },
            { id: 'AUDIT', label: 'Audit Trail' },
          ].map(t => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id as any)}
              className={`pb-3 border-b-2 transition-colors cursor-pointer ${
                activeTab === t.id
                  ? 'border-[#F5A623] text-white'
                  : 'border-transparent text-[#8A8B98] hover:text-white'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Tab 1: Lecturer Applications */}
        {activeTab === 'APPLICATIONS' && (
          <div className="space-y-6">
            {/* Filters */}
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-4">
              <div className="flex items-center gap-2">
                {(['ALL', 'PENDING', 'APPROVED', 'REJECTED'] as const).map(s => (
                  <button
                    key={s}
                    onClick={() => setStatusFilter(s)}
                    className={`px-3 py-1.5 text-xs font-mono uppercase tracking-wider border transition-colors cursor-pointer ${
                      statusFilter === s
                        ? 'border-[#F5A623] text-[#F5A623] bg-[#F5A623]/10'
                        : 'border-white/10 text-[#8A8B98] hover:text-white'
                    }`}
                  >
                    {s}
                  </button>
                ))}
              </div>

              <div className="relative">
                <input
                  type="text"
                  placeholder="Search name, email, department..."
                  value={searchQuery}
                  onChange={e => setSearchQuery(e.target.value)}
                  className="bg-[#080914] border border-white/15 px-3 py-1.5 text-xs font-mono text-white focus:outline-none focus:border-[#F5A623] w-full sm:w-64"
                />
              </div>
            </div>

            {/* Applications Table */}
            <div className="mounted-document p-0 overflow-x-auto">
              <table className="w-full min-w-[720px] text-left border-collapse font-body">
                <thead>
                  <tr className="border-b border-white/10 bg-[#070814] font-headline text-[0.65rem] tracking-[0.18em] uppercase text-[#7A7B8A]">
                    <th className="py-3 px-4">Applicant</th>
                    <th className="py-3 px-3">Department</th>
                    <th className="py-3 px-3">Institution</th>
                    <th className="py-3 px-3">Applied</th>
                    <th className="py-3 px-3">Status</th>
                    <th className="py-3 px-4 text-right">Administrative Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.04]">
                  {loading ? (
                    <tr>
                      <td colSpan={6} className="py-16 text-center font-mono text-xs text-[#8A8B98]">
                        Loading applications...
                      </td>
                    </tr>
                  ) : applications.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-16 text-center font-mono text-xs text-[#8A8B98]">
                        No lecturer applications match the designated criteria.
                      </td>
                    </tr>
                  ) : (
                    applications.map(app => {
                      const isPending = app.approval_status === 'PENDING';
                      const isApproved = app.approval_status === 'APPROVED';

                      return (
                      <tr key={app.id} className="hover:bg-white/[0.02] transition-colors">
                        <td className="py-4 px-4 text-xs text-white">
                          <div className="font-headline font-normal">{app.full_name || app.username}</div>
                          <div className="font-mono text-[0.68rem] text-[#8A8B98]">{app.email}</div>
                        </td>

                        <td className="py-4 px-3 font-mono text-xs text-[#A4A5B6]">
                          {app.department || '—'}
                        </td>

                        <td className="py-4 px-3 font-mono text-xs text-white">
                          {app.institution_name || 'Unassigned'}
                        </td>

                        <td className="py-4 px-3 font-mono text-[0.7rem] text-[#7A7B8A]">
                          {app.applied_at ? new Date(app.applied_at).toLocaleDateString() : '—'}
                        </td>

                        <td className="py-4 px-3 font-mono text-xs">
                          <span className={`inline-block px-2 py-0.5 border text-[0.65rem] uppercase tracking-wider ${
                            isApproved
                              ? 'border-[#22C55E]/40 text-[#22C55E] bg-[#22C55E]/10'
                              : isPending
                              ? 'border-[#F5A623]/40 text-[#F5A623] bg-[#F5A623]/10 animate-pulse'
                              : 'border-red-500/40 text-red-400 bg-red-500/10'
                          }`}>
                            {app.approval_status}
                          </span>
                          {app.approval_reason && (
                            <div className="text-[0.62rem] text-red-400/80 mt-1 line-clamp-1" title={app.approval_reason}>
                              Note: {app.approval_reason}
                            </div>
                          )}
                        </td>

                        <td className="py-4 px-4 text-right">
                          <div className="flex items-center justify-end gap-2">
                            {isPending ? (
                              <>
                                <button
                                  onClick={() => handleApprove(app)}
                                  disabled={actionLoading}
                                  className="btn btn-solid text-[0.65rem] px-3 py-1 font-medium tracking-wider uppercase cursor-pointer"
                                >
                                  ✓ Approve
                                </button>
                                <button
                                  onClick={() => setRejectingApp(app)}
                                  disabled={actionLoading}
                                  className="px-3 py-1 text-[0.65rem] border border-red-500/40 text-red-400 hover:bg-red-500/10 uppercase tracking-wider cursor-pointer"
                                >
                                  ✕ Reject
                                </button>
                              </>
                            ) : isApproved ? (
                              <button
                                onClick={() => setRejectingApp(app)}
                                disabled={actionLoading}
                                className="text-[0.65rem] text-[#8A8B98] hover:text-red-400 uppercase font-mono cursor-pointer"
                              >
                                Revoke Access
                              </button>
                            ) : (
                              <button
                                onClick={() => handleApprove(app)}
                                disabled={actionLoading}
                                className="text-[0.65rem] text-[#F5A623] hover:underline uppercase font-mono cursor-pointer"
                              >
                                Re-approve
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  }))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Tab 2: Institutions */}
        {activeTab === 'INSTITUTIONS' && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              {institutions.map(inst => (
                <div key={inst.id} className="mounted-document p-6 space-y-4 border border-white/10">
                  <div className="border-b border-white/10 pb-3 flex justify-between items-start">
                    <div>
                      <span className="font-mono text-[0.65rem] text-[#F5A623] tracking-widest uppercase block">
                        INSTITUTION CODE: {inst.code}
                      </span>
                      <h3 className="font-headline text-lg font-light text-white mt-1">
                        {inst.name}
                      </h3>
                    </div>
                  </div>

                  <div className="space-y-2 font-mono text-xs text-[#8A8B98]">
                    <div className="flex justify-between">
                      <span>Email Domain:</span>
                      <span className="text-white">{inst.domain || 'All domains'}</span>
                    </div>
                    <div className="flex justify-between">
                      <span>Enrolled Members:</span>
                      <span className="text-white">{inst.member_count} accounts</span>
                    </div>
                    <div className="flex justify-between">
                      <span>Active Groups:</span>
                      <span className="text-white">{inst.group_count} cohorts</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Tab 3: Student Invitations */}
        {activeTab === 'INVITATIONS' && (
          <div className="space-y-6">
            <div className="mounted-document p-0 overflow-hidden">
              <table className="w-full text-left border-collapse font-body">
                <thead>
                  <tr className="border-b border-white/10 bg-[#070814] font-headline text-[0.65rem] tracking-[0.18em] uppercase text-[#7A7B8A]">
                    <th className="py-3 px-4">Institution</th>
                    <th className="py-3 px-3">Designated Group</th>
                    <th className="py-3 px-3">Issued By</th>
                    <th className="py-3 px-3">Uses / Max</th>
                    <th className="py-3 px-3">Expires</th>
                    <th className="py-3 px-3">Status</th>
                    <th className="py-3 px-4 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.04]">
                  {invitations.length === 0 && (
                    <tr>
                      <td colSpan={7} className="py-16 text-center font-mono text-xs text-[#8A8B98]">
                        No student invitation links currently generated.
                      </td>
                    </tr>
                  )}
                  {invitations.map(inv => (
                    <tr key={inv.id} className="hover:bg-white/[0.02] transition-colors">
                      <td className="py-4 px-4 text-xs text-white font-headline">
                        {inv.institution_name}
                      </td>
                      <td className="py-4 px-3 font-mono text-xs text-[#A4A5B6]">
                        {inv.group_name || 'Open Cohort'}
                      </td>
                      <td className="py-4 px-3 font-mono text-xs text-white">
                        {inv.created_by_name}
                      </td>
                      <td className="py-4 px-3 font-mono text-xs text-white">
                        {inv.used_count} / {inv.max_uses}
                      </td>
                      <td className="py-4 px-3 font-mono text-[0.7rem] text-[#7A7B8A]">
                        {new Date(inv.expires_at).toLocaleDateString()}
                      </td>
                      <td className="py-4 px-3 font-mono text-xs">
                        {inv.is_revoked ? (
                          <span className="text-red-400">Revoked</span>
                        ) : inv.is_expired ? (
                          <span className="text-[#8A8B98]">Expired</span>
                        ) : (
                          <span className="text-[#22C55E]">Active</span>
                        )}
                      </td>
                      <td className="py-4 px-4 text-right">
                        {!inv.is_revoked && !inv.is_expired && (
                          <button
                            onClick={() => handleRevokeInvite(inv.id)}
                            className="text-[0.65rem] text-red-400 hover:underline uppercase font-mono cursor-pointer"
                          >
                            Revoke
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Tab 4: Audit Trail */}
        {activeTab === 'AUDIT' && (
          <div className="space-y-4">
            <div className="mounted-document p-0 overflow-hidden">
              <table className="w-full text-left border-collapse font-body">
                <thead>
                  <tr className="border-b border-white/10 bg-[#070814] font-headline text-[0.65rem] tracking-[0.18em] uppercase text-[#7A7B8A]">
                    <th className="py-3 px-4">Timestamp</th>
                    <th className="py-3 px-3">Administrator / Actor</th>
                    <th className="py-3 px-3">Action Event</th>
                    <th className="py-3 px-3">Target</th>
                    <th className="py-3 px-4">Event Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/[0.04] font-mono text-xs">
                  {auditLogs.map(l => (
                    <tr key={l.id} className="hover:bg-white/[0.02]">
                      <td className="py-3 px-4 text-[0.7rem] text-[#7A7B8A] whitespace-nowrap">
                        {new Date(l.created_at).toLocaleString()}
                      </td>
                      <td className="py-3 px-3 text-white">
                        {l.actor_name}
                      </td>
                      <td className="py-3 px-3 text-[#F5A623] font-semibold">
                        {l.action}
                      </td>
                      <td className="py-3 px-3 text-[#A4A5B6]">
                        {l.target_name || '—'}
                      </td>
                      <td className="py-3 px-4 text-[#8A8B98] text-[0.7rem]">
                        {JSON.stringify(l.details || {})}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Rejection Modal */}
        {rejectingApp && (
          <div className="fixed inset-0 bg-black/85 backdrop-blur-sm z-50 flex items-center justify-center p-6">
            <div className="w-full max-w-md mounted-document p-8 space-y-6 border border-red-500/40 animate-in fade-in zoom-in-95">
              <div className="border-b border-white/10 pb-3">
                <span className="font-mono text-[0.65rem] text-red-400 tracking-widest uppercase block">
                  ACCESS CONTROL DECISION
                </span>
                <h3 className="font-headline text-2xl font-light text-white mt-1">
                  Reject Lecturer Application
                </h3>
              </div>

              <p className="font-body text-xs text-[#A4A5B6]">
                You are about to deny faculty review privileges to{' '}
                <span className="text-white font-semibold">
                  {rejectingApp.full_name || rejectingApp.username}
                </span>{' '}
                ({rejectingApp.email}). The applicant will remain recorded in the registry without reviewer permissions.
              </p>

              <form onSubmit={handleConfirmReject} className="space-y-4 font-mono text-xs">
                <div>
                  <label className="block text-[#8A8B98] uppercase tracking-wider mb-1">
                    Rejection Reason (Visible to applicant):
                  </label>
                  <textarea
                    rows={3}
                    placeholder="e.g. Unverified academic credentials or incorrect institutional affiliation."
                    value={rejectReason}
                    onChange={e => setRejectReason(e.target.value)}
                    className="w-full bg-[#080914] border border-white/15 px-3 py-2 text-white focus:outline-none focus:border-red-400"
                  />
                </div>

                <div className="flex items-center justify-end gap-3 pt-2">
                  <button
                    type="button"
                    onClick={() => { setRejectingApp(null); setRejectReason(''); }}
                    className="px-4 py-2 border border-white/15 text-xs text-[#8A8B98] hover:text-white"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={actionLoading}
                    className="px-5 py-2 text-xs font-headline uppercase tracking-wider bg-red-600 hover:bg-red-500 text-white cursor-pointer"
                  >
                    Confirm Rejection
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* Create Institution Modal */}
        {isInstModalOpen && (
          <div className="fixed inset-0 bg-black/85 backdrop-blur-sm z-50 flex items-center justify-center p-6">
            <div className="w-full max-w-md mounted-document p-8 space-y-6 border border-white/20 animate-in fade-in zoom-in-95">
              <div className="border-b border-white/10 pb-3">
                <span className="font-mono text-[0.65rem] text-[#6EC8FF] tracking-widest uppercase block">
                  MULTI-TENANT SETUP
                </span>
                <h3 className="font-headline text-2xl font-light text-white mt-1">
                  Register New Institution
                </h3>
              </div>

              <form onSubmit={handleCreateInstitution} className="space-y-4 font-mono text-xs">
                <div>
                  <label className="block text-[#8A8B98] uppercase tracking-wider mb-1">Institution Name:</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Oxford Academic Center"
                    value={newInstName}
                    onChange={e => setNewInstName(e.target.value)}
                    className="w-full bg-[#080914] border border-white/15 px-3 py-2 text-white focus:outline-none focus:border-[#F5A623]"
                  />
                </div>

                <div>
                  <label className="block text-[#8A8B98] uppercase tracking-wider mb-1">Code / Prefix:</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. OXF"
                    value={newInstCode}
                    onChange={e => setNewInstCode(e.target.value)}
                    className="w-full bg-[#080914] border border-white/15 px-3 py-2 text-white uppercase focus:outline-none focus:border-[#F5A623]"
                  />
                </div>

                <div>
                  <label className="block text-[#8A8B98] uppercase tracking-wider mb-1">Domain (Optional):</label>
                  <input
                    type="text"
                    placeholder="e.g. ox.ac.uk"
                    value={newInstDomain}
                    onChange={e => setNewInstDomain(e.target.value)}
                    className="w-full bg-[#080914] border border-white/15 px-3 py-2 text-white focus:outline-none focus:border-[#F5A623]"
                  />
                </div>

                <div className="flex items-center justify-end gap-3 pt-2">
                  <button
                    type="button"
                    onClick={() => setIsInstModalOpen(false)}
                    className="px-4 py-2 border border-white/15 text-xs text-[#8A8B98] hover:text-white"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={actionLoading}
                    className="btn btn-solid px-5 py-2 text-xs font-headline uppercase tracking-wider cursor-pointer"
                  >
                    Save Institution
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* Create Invitation Modal */}
        {isInviteModalOpen && (
          <div className="fixed inset-0 bg-black/85 backdrop-blur-sm z-50 flex items-center justify-center p-6">
            <div className="w-full max-w-md mounted-document p-8 space-y-6 border border-[#F5A623]/40 animate-in fade-in zoom-in-95">
              <div className="border-b border-white/10 pb-3">
                <span className="font-mono text-[0.65rem] text-[#F5A623] tracking-widest uppercase block">
                  STUDENT RECRUITMENT & ENROLLMENT
                </span>
                <h3 className="font-headline text-2xl font-light text-white mt-1">
                  Issue College Invitation Link
                </h3>
              </div>

              {createdInviteUrl ? (
                <div className="space-y-4 font-mono text-xs">
                  <div className="p-4 bg-[#22C55E]/10 border border-[#22C55E]/40 text-[#22C55E]">
                    ✓ Invitation link generated successfully!
                  </div>
                  <div>
                    <label className="block text-[#8A8B98] mb-1">Shareable Student URL:</label>
                    <input
                      type="text"
                      readOnly
                      value={createdInviteUrl}
                      className="w-full bg-[#080914] border border-white/20 p-2.5 text-xs text-white selection:bg-[#F5A623]"
                    />
                  </div>
                  <div className="flex justify-end gap-3 pt-2">
                    <button
                      onClick={() => {
                        navigator.clipboard.writeText(createdInviteUrl);
                        alert('Invitation link copied to clipboard!');
                      }}
                      className="btn btn-solid px-4 py-2 text-xs font-headline uppercase cursor-pointer"
                    >
                      Copy Link
                    </button>
                    <button
                      onClick={() => setIsInviteModalOpen(false)}
                      className="px-4 py-2 border border-white/15 text-xs text-white"
                    >
                      Close
                    </button>
                  </div>
                </div>
              ) : (
                <form onSubmit={handleCreateInvite} className="space-y-4 font-mono text-xs">
                  <div>
                    <label className="block text-[#8A8B98] uppercase tracking-wider mb-1">Max Uses:</label>
                    <input
                      type="number"
                      min={1}
                      max={500}
                      value={inviteUses}
                      onChange={e => setInviteUses(Number(e.target.value))}
                      className="w-full bg-[#080914] border border-white/15 px-3 py-2 text-white focus:outline-none focus:border-[#F5A623]"
                    />
                  </div>

                  <div>
                    <label className="block text-[#8A8B98] uppercase tracking-wider mb-1">Validity (Days):</label>
                    <input
                      type="number"
                      min={1}
                      max={90}
                      value={inviteDays}
                      onChange={e => setInviteDays(Number(e.target.value))}
                      className="w-full bg-[#080914] border border-white/15 px-3 py-2 text-white focus:outline-none focus:border-[#F5A623]"
                    />
                  </div>

                  <p className="text-[0.68rem] text-[#8A8B98]">
                    Links are cryptographically signed and hash-validated. Invitations strictly provision student-tier accounts.
                  </p>

                  <div className="flex items-center justify-end gap-3 pt-2">
                    <button
                      type="button"
                      onClick={() => setIsInviteModalOpen(false)}
                      className="px-4 py-2 border border-white/15 text-xs text-[#8A8B98] hover:text-white"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={actionLoading}
                      className="btn btn-solid px-5 py-2 text-xs font-headline uppercase tracking-wider cursor-pointer"
                    >
                      Generate Link
                    </button>
                  </div>
                </form>
              )}
            </div>
          </div>
        )}

      </main>
    </div>
  );
}
