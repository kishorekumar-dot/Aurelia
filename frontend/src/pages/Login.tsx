import { useEffect, useRef, useState } from 'react';
import { useNavigate, useLocation, Link } from 'react-router-dom';
import { ParticleOrb3D } from '../components/ParticleOrb3D';
import { api } from '../services/api';
import { TOKEN_KEY, AUTH_KEY, USER_KEY } from '../utils/auth';

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (config: { client_id: string; callback: (response: { credential: string }) => void }) => void;
          renderButton: (parent: HTMLElement, options: Record<string, string>) => void;
        };
      };
    };
  }
}

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isExpanding, setIsExpanding] = useState(false);
  const [googleReady, setGoogleReady] = useState(false);
  const [googleNote, setGoogleNote] = useState<string | null>(null);
  const [googleRole, setGoogleRole] = useState<'student' | 'lecturer'>('student');
  const googleButtonRef = useRef<HTMLDivElement | null>(null);
  const googleRoleRef = useRef(googleRole);
  googleRoleRef.current = googleRole;

  const executeLoginSuccess = (
    userData: {
      id: string | number;
      email: string;
      role: string;
      name?: string;
      department?: string;
      institution_id?: number;
      approval_status?: string;
      approval_reason?: string;
      applied_at?: string;
    },
    token: string,
  ) => {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem('aurelia_token', token);
    localStorage.setItem('academic_review_token', token);

    const authObj = {
      id: userData.id,
      email: userData.email,
      role: userData.role.toUpperCase(),
      name: userData.name || userData.email.split('@')[0],
      department: userData.department || '',
      institution_id: userData.institution_id,
      approval_status: userData.approval_status || (userData.role.toUpperCase() === 'LECTURER' ? 'PENDING' : 'APPROVED'),
      approval_reason: userData.approval_reason,
      applied_at: userData.applied_at,
    };
    localStorage.setItem(AUTH_KEY, JSON.stringify(authObj));
    localStorage.setItem(USER_KEY, JSON.stringify(authObj));

    const targetRole = userData.role.toUpperCase();
    const approvalStatus = (authObj.approval_status || 'APPROVED').toUpperCase();
    let destination = '/dashboard';
    if (targetRole === 'ADMIN') destination = '/admin';
    else if (targetRole === 'STUDENT') destination = '/student';
    else if (approvalStatus === 'PENDING' || approvalStatus === 'REJECTED') destination = '/pending-approval';
    else {
      const fromPath = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
      if (fromPath && !fromPath.startsWith('/student') && !fromPath.startsWith('/admin')) destination = fromPath;
    }

    setIsExpanding(true);
    setTimeout(() => navigate(destination), 700);
  };

  const finishGoogle = async (credential: string) => {
    setError(null);
    setLoading(true);
    try {
      const data = await api.loginWithGoogle(credential, googleRoleRef.current);
      executeLoginSuccess(
        {
          id: data.user.id,
          email: data.user.email,
          role: data.user.role.toUpperCase(),
          name: data.user.full_name || data.user.username,
          department: data.user.department || '',
          institution_id: data.user.institution_id,
          approval_status: data.user.approval_status,
          approval_reason: data.user.approval_reason,
          applied_at: data.user.applied_at,
        },
        data.access_token,
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Google sign-in failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let cancelled = false;
    api.getGoogleConfig()
      .then((config) => {
        if (cancelled) return;
        if (!config.enabled || !config.client_id) {
          setGoogleNote('Google sign-in is on this page. The Google account chooser opens after the Google client ID is added to the server settings.');
          return;
        }
        const script = document.createElement('script');
        script.src = 'https://accounts.google.com/gsi/client';
        script.async = true;
        script.onload = () => {
          if (cancelled || !window.google || !googleButtonRef.current) return;
          window.google.accounts.id.initialize({
            client_id: config.client_id as string,
            callback: (response) => { void finishGoogle(response.credential); },
          });
          window.google.accounts.id.renderButton(googleButtonRef.current, {
            theme: 'outline',
            size: 'large',
            width: '320',
            text: 'signin_with',
          });
          setGoogleReady(true);
        };
        script.onerror = () => setGoogleNote('Google sign-in could not be loaded.');
        document.body.appendChild(script);
      })
      .catch(() => setGoogleNote('Google sign-in is unavailable right now.'));
    return () => { cancelled = true; };
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const userEmail = email.trim();
    if (!userEmail || !password) {
      setError('Please enter both email and password.');
      return;
    }
    setLoading(true);
    try {
      const data = await api.login(userEmail, password);
      executeLoginSuccess(
        {
          id: data.user.id,
          email: data.user.email,
          role: data.user.role.toUpperCase(),
          name: data.user.full_name || data.user.username,
          department: data.user.department || '',
          institution_id: data.user.institution_id,
          approval_status: data.user.approval_status,
          approval_reason: data.user.approval_reason,
          applied_at: data.user.applied_at,
        },
        data.access_token,
      );
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Invalid email or password.';
      setError(msg === 'Failed to fetch' ? 'Cannot reach the review server. Start the backend and try again.' : msg);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="relative min-h-screen w-full bg-black text-white flex flex-col items-center justify-center overflow-hidden font-sans">
      <div className="grain" aria-hidden="true" />
      <div className={`fixed inset-0 flex items-center justify-center transition-all duration-1000 z-0 pointer-events-none ${isExpanding ? 'opacity-0' : 'opacity-85'}`}>
        <ParticleOrb3D size={620} status="idle" />
      </div>

      <header className="absolute top-0 left-0 right-0 z-20 flex items-center justify-between px-8 py-7">
        <Link to="/" className="text-[15.5px] font-semibold tracking-tight text-white">
          Aurelia<span className="font-normal text-white/50">.ai</span>
        </Link>
        <Link to="/" className="text-xs text-white/60 hover:text-white">Back to Home →</Link>
      </header>

      <main className="relative z-10 w-full max-w-[420px] px-6">
        <div className="rounded-xl border border-white/15 bg-black/70 backdrop-blur-2xl p-8 shadow-2xl">
          <div className="text-center mb-6">
            <h1 className="text-2xl font-medium tracking-tight text-white mb-2">Sign In</h1>
            <p className="text-xs text-[#9a9a9a] leading-relaxed">
              Sign in with your email or Google account. Your workspace opens from the account itself.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-[11px] font-medium tracking-wider text-white/70 uppercase mb-1.5">Email</label>
              <input
                type="email"
                required
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@university.edu"
                className="w-full h-10 px-3.5 rounded-md bg-white/[0.04] border border-white/15 text-white placeholder-white/30 text-xs focus:outline-none focus:border-white/60"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium tracking-wider text-white/70 uppercase mb-1.5">Password</label>
              <input
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter password"
                className="w-full h-10 px-3.5 rounded-md bg-white/[0.04] border border-white/15 text-white placeholder-white/30 text-xs focus:outline-none focus:border-white/60"
              />
            </div>
            {error && <div className="p-2.5 rounded-md border border-red-500/30 bg-red-500/10 text-xs text-red-300" role="alert">{error}</div>}
            <button type="submit" disabled={loading || isExpanding} className="btn btn-solid w-full mt-2 h-11 text-xs font-semibold tracking-wide uppercase">
              {loading || isExpanding ? 'Signing In...' : 'Sign In →'}
            </button>
          </form>

          <div className="mt-5 pt-5 border-t border-white/10 space-y-3">
            <div className="flex items-center gap-3 text-[11px] uppercase tracking-wider text-white/35">
              <span className="h-px flex-1 bg-white/10" />
              or
              <span className="h-px flex-1 bg-white/10" />
            </div>
            <p className="text-[11px] text-white/45 text-center">New Google account</p>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setGoogleRole('student')}
                className={`h-9 rounded-md border text-xs ${googleRole === 'student' ? 'border-white/40 bg-white/10 text-white' : 'border-white/10 text-white/55'}`}
              >
                Student
              </button>
              <button
                type="button"
                onClick={() => setGoogleRole('lecturer')}
                className={`h-9 rounded-md border text-xs ${googleRole === 'lecturer' ? 'border-white/40 bg-white/10 text-white' : 'border-white/10 text-white/55'}`}
              >
                Lecturer
              </button>
            </div>
            <p className="text-[11px] text-white/40 text-center">
              This choice is used only when the Google account is new. Lecturers still wait for administrator approval.
            </p>
            <div ref={googleButtonRef} className={`flex justify-center ${googleReady ? 'min-h-[40px]' : 'hidden'}`} />
            {!googleReady && (
              <button
                type="button"
                className="w-full h-11 rounded-md border border-white/20 bg-white text-black text-xs font-semibold flex items-center justify-center gap-2"
                onClick={() => setGoogleNote('Google sign-in needs a Google client ID in the server settings before the account chooser can open.')}
              >
                <svg width="16" height="16" viewBox="0 0 48 48" aria-hidden="true">
                  <path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.3 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 8 3.1l5.7-5.7C34.2 6.1 29.4 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.5-.4-3.5z"/>
                  <path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 16 19 12 24 12c3.1 0 5.8 1.2 8 3.1l5.7-5.7C34.2 6.1 29.4 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/>
                  <path fill="#4CAF50" d="M24 44c5.2 0 10-2 13.6-5.2l-6.3-5.3C29.2 35.1 26.7 36 24 36c-5.3 0-9.7-3.3-11.3-7.9l-6.5 5C9.6 39.6 16.2 44 24 44z"/>
                  <path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-1.1 3.2-3.5 5.7-6.6 7.1l6.3 5.3C37.3 38.3 44 33 44 24c0-1.3-.1-2.5-.4-3.5z"/>
                </svg>
                Sign in with Google
              </button>
            )}
            {googleNote && <p className="text-[11px] text-white/45 text-center">{googleNote}</p>}
          </div>

          <div className="mt-6 pt-5 border-t border-white/10 text-center">
            <p className="text-xs text-white/50">
              Don&apos;t have an account?{' '}
              <Link to="/register" className="text-white hover:underline font-medium">Sign Up</Link>
            </p>
            <p className="text-[11px] text-white/35 mt-2">
              New lecturer accounts wait for administrator approval before the class workspace opens.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
