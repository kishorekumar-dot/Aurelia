// src/pages/Register.tsx
import { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { ParticleOrb3D } from '../components/ParticleOrb3D';
import { api } from '../services/api';

export default function Register() {
  const navigate = useNavigate();
  const searchParams = new URLSearchParams(window.location.search);
  const inviteToken = searchParams.get('invite');

  const [selectedRole, setSelectedRole] = useState<'lecturer' | 'student'>('student');
  const [formData, setFormData] = useState({
    fullName: '',
    email: '',
    username: '',
    password: '',
    department: '',
  });
  const [inviteInfo, setInviteInfo] = useState<{
    valid: boolean;
    institution_name?: string;
    group_name?: string;
    reason?: string;
  } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (inviteToken) {
      setSelectedRole('student');
      api.verifyInvitation(inviteToken).then(res => {
        setInviteInfo(res);
        if (!res.valid) {
          setError(res.reason || 'This invitation link is invalid or expired.');
        }
      }).catch(() => {
        setError('Failed to verify invitation link.');
      });
    }
  }, [inviteToken]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    if (formData.password.length < 8) {
      setError('Password must be at least 8 characters long.');
      setLoading(false);
      return;
    }

    try {
      const data = await api.register({
        username: formData.username || formData.email.split('@')[0],
        email: formData.email,
        password: formData.password,
        role: inviteToken ? 'student' : selectedRole,
        full_name: formData.fullName,
        department: formData.department,
        invite_token: inviteToken || undefined,
      });

      localStorage.setItem('academic_review_token', data.access_token as string);
      localStorage.setItem('aurelia_token', data.access_token as string);
      const authObj = {
        id: data.user.id,
        email: formData.email,
        role: (data.user.role || selectedRole).toUpperCase(),
        name: formData.fullName || formData.username,
        department: formData.department,
        approval_status: data.user.approval_status || ((data.user.role || selectedRole).toLowerCase() === 'lecturer' ? 'PENDING' : 'APPROVED'),
        approval_reason: data.user.approval_reason,
      };
      localStorage.setItem('aurelia_auth', JSON.stringify(authObj));
      localStorage.setItem('aurelia_user', JSON.stringify(authObj));

      if (data.user.role === 'lecturer' && data.user.approval_status === 'PENDING') {
        navigate('/pending-approval');
      } else if (data.user.role === 'student' || selectedRole === 'student') {
        navigate('/student');
      } else {
        navigate('/dashboard');
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Registration failed. Please check your details and try again.';
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-black text-white flex flex-col items-center justify-center relative overflow-hidden px-6 font-sans">
      {/* Film grain overlay */}
      <div className="grain" aria-hidden="true" />

      {/* Dimmed particle orb in background */}
      <div className="absolute inset-0 flex items-center justify-center opacity-40 pointer-events-none -z-10">
        <ParticleOrb3D size={560} status="idle" />
      </div>

      {/* Top Header Logo */}
      <header className="absolute top-0 left-0 right-0 z-20 flex items-center justify-between px-8 py-7">
        <Link 
          to="/" 
          className="inline-flex items-center gap-2.5 text-white hover:text-white/80 transition-opacity"
          aria-label="Aurelia Home"
        >
          <svg className="w-5 h-5 text-white" viewBox="0 0 24 24" fill="currentColor">
            <g transform="rotate(-30 12 12)">
              <circle cx="7.3" cy="3.2" r="1.45" />
              <rect x="5.5" y="4.7" width="3.6" height="14.6" rx="1.8" />
              <rect x="14.9" y="4.7" width="3.6" height="14.6" rx="1.8" />
              <circle cx="16.7" cy="20.8" r="1.45" />
            </g>
          </svg>
          <span className="text-[15.5px] font-semibold tracking-tight text-white">
            Aurelia<span className="font-normal text-white/50">.ai</span>
          </span>
        </Link>

        <Link
          to="/login"
          className="text-xs text-white/60 hover:text-white transition-colors tracking-wide flex items-center gap-1.5"
        >
          <span>Already registered? Sign in</span>
          <span>→</span>
        </Link>
      </header>

      {/* Register Form Card */}
      <main className="w-full max-w-lg rounded-xl border border-white/15 bg-black/75 backdrop-blur-2xl p-8 sm:p-10 shadow-2xl shadow-black/80 relative z-10 my-16">
        <div className="text-center mb-6">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/[0.06] border border-white/10 text-[11px] text-[#9a9a9a] uppercase tracking-wider mb-3">
            Sign Up
          </div>
          <h1 className="text-2xl font-medium tracking-tight text-white mb-2">
            Create Account
          </h1>
          <p className="text-xs text-[#9a9a9a]">
            Create your lecturer or student account to get started.
          </p>
        </div>

        {/* College Invitation Acceptance Banner */}
        {inviteInfo && inviteInfo.valid && (
          <div className="mb-6 p-3.5 rounded-lg border border-[#22C55E]/40 bg-[#22C55E]/10 font-mono text-xs text-[#22C55E] space-y-1">
            <div className="font-semibold flex items-center gap-1.5">
              <span>✓</span> College Invitation Accepted
            </div>
            <div className="text-[0.72rem] text-white/90">
              Enrolling into: <span className="font-semibold text-white">{inviteInfo.institution_name}</span>
              {inviteInfo.group_name && <span> · Cohort: <span className="font-semibold text-white">{inviteInfo.group_name}</span></span>}
            </div>
          </div>
        )}

        {/* Role Toggle */}
        {!inviteToken && (
          <div className="space-y-2 mb-6">
            <div className="grid grid-cols-2 p-1 rounded-lg bg-white/[0.04] border border-white/10 gap-1">
              <button
                type="button"
                onClick={() => setSelectedRole('student')}
                className={`py-2 px-3 text-xs rounded-md transition-all font-medium cursor-pointer ${
                  selectedRole === 'student'
                    ? 'bg-gradient-to-b from-white/20 to-white/5 text-white border border-white/25 shadow-sm'
                    : 'text-white/60 hover:text-white'
                }`}
              >
                Student
              </button>
              <button
                type="button"
                onClick={() => setSelectedRole('lecturer')}
                className={`py-2 px-3 text-xs rounded-md transition-all font-medium cursor-pointer ${
                  selectedRole === 'lecturer'
                    ? 'bg-gradient-to-b from-white/20 to-white/5 text-white border border-white/25 shadow-sm'
                    : 'text-white/60 hover:text-white'
                }`}
              >
                Lecturer (Requires Approval)
              </button>
            </div>
            {selectedRole === 'lecturer' && (
              <p className="text-[0.7rem] text-[#F5A623] font-mono px-1">
                Notice: Lecturer accounts undergo institutional review before review desk permissions are activated.
              </p>
            )}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-[11px] font-medium tracking-wider text-white/70 uppercase mb-1.5">Full Name</label>
            <input 
              type="text" 
              required 
              value={formData.fullName} 
              onChange={e => setFormData({ ...formData, fullName: e.target.value })}
              placeholder={selectedRole === 'lecturer' ? "Prof. Eleanor Vance" : "Marcus Chen"} 
              className="w-full h-10 px-3.5 rounded-md bg-white/[0.04] border border-white/15 text-white placeholder-white/30 text-xs focus:outline-none focus:border-white/60 transition-all" 
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] font-medium tracking-wider text-white/70 uppercase mb-1.5">Username</label>
              <input 
                type="text" 
                required 
                value={formData.username} 
                onChange={e => setFormData({ ...formData, username: e.target.value })}
                placeholder="evance" 
                className="w-full h-10 px-3.5 rounded-md bg-white/[0.04] border border-white/15 text-white placeholder-white/30 text-xs focus:outline-none focus:border-white/60 transition-all" 
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium tracking-wider text-white/70 uppercase mb-1.5">Department</label>
              <input 
                type="text" 
                required 
                value={formData.department} 
                onChange={e => setFormData({ ...formData, department: e.target.value })}
                placeholder="Computer Science" 
                className="w-full h-10 px-3.5 rounded-md bg-white/[0.04] border border-white/15 text-white placeholder-white/30 text-xs focus:outline-none focus:border-white/60 transition-all" 
              />
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-medium tracking-wider text-white/70 uppercase mb-1.5">Email</label>
            <input 
              type="email" 
              required 
              value={formData.email} 
              onChange={e => setFormData({ ...formData, email: e.target.value })}
              placeholder="user@university.edu" 
              className="w-full h-10 px-3.5 rounded-md bg-white/[0.04] border border-white/15 text-white placeholder-white/30 text-xs focus:outline-none focus:border-white/60 transition-all" 
            />
          </div>

          <div>
            <label className="block text-[11px] font-medium tracking-wider text-white/70 uppercase mb-1.5">Password</label>
            <input 
              type="password" 
              required 
              value={formData.password} 
              onChange={e => setFormData({ ...formData, password: e.target.value })}
              placeholder="Minimum 8 characters" 
              className="w-full h-10 px-3.5 rounded-md bg-white/[0.04] border border-white/15 text-white placeholder-white/30 text-xs focus:outline-none focus:border-white/60 transition-all" 
            />
          </div>

          {error && (
            <div className="p-2.5 rounded-md border border-red-500/30 bg-red-500/10 text-xs text-red-300">
              {error}
            </div>
          )}

          <button 
            type="submit" 
            disabled={loading}
            className="btn btn-solid w-full mt-3 h-11 text-xs font-semibold tracking-wide uppercase"
          >
            {loading ? 'Registering...' : 'Sign Up →'}
          </button>
        </form>

        <div className="mt-6 pt-5 border-t border-white/10 text-center">
          <p className="text-xs text-white/50">
            Already have an account?{' '}
            <Link to="/login" className="text-white hover:underline font-medium">Sign in here</Link>
          </p>
        </div>
      </main>

      <div className="text-center text-[11px] text-white/30 tracking-widest uppercase mb-6">
        Aurelia Engine · Encrypted Audit Ledger
      </div>
    </div>
  );
}
