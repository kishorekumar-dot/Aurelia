// src/pages/PendingApproval.tsx
import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { api } from '../services/api';
import { getAuthUser, logout, AUTH_KEY, USER_KEY } from '../utils/auth';

export default function PendingApproval() {
  const navigate = useNavigate();
  const [user, setUser] = useState(getAuthUser());
  const [isChecking, setIsChecking] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    const role = (user?.role || '').toUpperCase();
    if (role === 'STUDENT') navigate('/student', { replace: true });
    if (role === 'ADMIN') navigate('/admin', { replace: true });
    if (role === 'LECTURER' && (user?.approval_status || '').toUpperCase() === 'APPROVED') {
      navigate('/dashboard', { replace: true });
    }
  }, [navigate, user]);

  const checkStatus = async () => {
    setIsChecking(true);
    setMessage(null);
    try {
      const fresh = await api.getMe();
      const updated = {
        ...user,
        id: fresh.id,
        email: fresh.email,
        role: fresh.role.toUpperCase(),
        name: fresh.full_name || fresh.username,
        department: fresh.department || '',
        approval_status: fresh.approval_status || 'PENDING',
        approval_reason: fresh.approval_reason,
      };
      localStorage.setItem(AUTH_KEY, JSON.stringify(updated));
      localStorage.setItem(USER_KEY, JSON.stringify(updated));
      setUser(updated as any);

      if (updated.approval_status === 'APPROVED') {
        setMessage('Your account has been approved! Redirecting to review dashboard...');
        setTimeout(() => navigate('/dashboard'), 1500);
      } else {
        setMessage(`Status updated: ${updated.approval_status}.`);
      }
    } catch {
      setMessage('Could not refresh status at this time. Please try again.');
    } finally {
      setIsChecking(false);
    }
  };

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const status = (user?.approval_status || 'PENDING').toUpperCase();
  const isRejected = status === 'REJECTED';

  return (
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      <div className="grain" aria-hidden="true" />
      <AureliaHeader />

      <main className="flex-1 max-w-3xl w-full mx-auto px-6 pt-32 pb-16 relative z-10 flex flex-col justify-center">
        <div className="mounted-document p-8 md:p-12 space-y-8 border border-white/15">
          <div className="border-b border-white/10 pb-6 flex items-start justify-between gap-4">
            <div>
              <div className="badge mb-3">
                <span className={isRejected ? 'text-[#EF4444]' : 'text-[#F5A623]'}>
                  {isRejected ? 'Access Decision' : 'Verification Queue'}
                </span>
              </div>
              <h1 className="text-2xl md:text-3xl font-medium text-white tracking-tight">
                {isRejected ? 'Lecturer Access Request Rejected' : 'Lecturer Account Pending Approval'}
              </h1>
              <p className="font-mono text-xs text-[#8A8B98] mt-2">
                Applicant: <span className="text-white">{user?.name || user?.email}</span> ({user?.email})
              </p>
            </div>

            <div className={`px-3 py-1 text-xs font-mono border uppercase tracking-wider ${
              isRejected
                ? 'border-red-500/40 bg-red-500/10 text-red-400'
                : 'border-[#F5A623]/40 bg-[#F5A623]/10 text-[#F5A623] animate-pulse'
            }`}>
              {status}
            </div>
          </div>

          <div className="space-y-4 font-body text-sm text-[#A4A5B6] leading-relaxed">
            {isRejected ? (
              <div className="space-y-3">
                <p>
                  An institutional administrator has reviewed and rejected your application for faculty review privileges.
                </p>
                {user?.approval_reason && (
                  <div className="p-4 bg-red-500/10 border border-red-500/30 font-mono text-xs text-red-300">
                    <span className="font-semibold block text-red-200 mb-1">Reason provided by administrator:</span>
                    {user.approval_reason}
                  </div>
                )}
                <p className="text-xs text-[#8A8B98]">
                  If you believe this decision is in error, please contact your university department administrator or system registry.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                <p>
                  Thank you for registering as a faculty lecturer in AURELIA. To safeguard student academic work and evaluation integrity, all lecturer accounts require administrative verification before evaluation privileges are granted.
                </p>
                <div className="p-4 bg-[#080914] border border-white/10 space-y-2 font-mono text-xs">
                  <div className="text-white font-headline">Registration Details:</div>
                  <div className="flex justify-between text-[#8A8B98]">
                    <span>Department:</span>
                    <span className="text-white">{user?.department || 'Department of Computer Science'}</span>
                  </div>
                  <div className="flex justify-between text-[#8A8B98]">
                    <span>Account ID:</span>
                    <span className="text-white">#{user?.id || '—'}</span>
                  </div>
                  <div className="flex justify-between text-[#8A8B98]">
                    <span>Review Desk Permissions:</span>
                    <span className="text-[#F5A623]">Pending Administrator Approval</span>
                  </div>
                </div>
                <p className="text-xs text-[#8A8B98]">
                  Your application is currently visible in the administrator approval queue. Once approved, you will have full access to create project groups, assign rubrics, and publish verified assessments.
                </p>
              </div>
            )}

            {message && (
              <div className="p-3 bg-white/[0.04] border border-white/10 font-mono text-xs text-white">
                {message}
              </div>
            )}
          </div>

          <div className="border-t border-white/10 pt-6 flex flex-col sm:flex-row items-center justify-between gap-4">
            <button
              onClick={checkStatus}
              disabled={isChecking}
              className="btn btn-solid w-full sm:w-auto text-xs px-6 py-2.5 font-medium uppercase tracking-wider cursor-pointer"
            >
              {isChecking ? 'Checking status...' : '↻ Refresh Approval Status'}
            </button>

            <button
              onClick={handleLogout}
              className="btn btn-ghost w-full sm:w-auto text-xs px-5 py-2 text-[#8A8B98] hover:text-white"
            >
              Sign Out
            </button>
          </div>
        </div>
      </main>
    </div>
  );
}
