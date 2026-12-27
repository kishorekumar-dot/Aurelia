import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';

export function AureliaHeader() {
  const location = useLocation();
  const navigate = useNavigate();
  const [role, setRole] = useState<'LECTURER' | 'STUDENT' | 'ADMIN'>('LECTURER');
  const [approvalStatus, setApprovalStatus] = useState('APPROVED');
  const [currentUser, setCurrentUser] = useState<{ name?: string; email?: string; role?: string } | null>(null);
  const [hasToken, setHasToken] = useState(false);

  useEffect(() => {
    try {
      const token = localStorage.getItem('academic_review_token') || localStorage.getItem('aurelia_token');
      setHasToken(!!token);
      const auth = localStorage.getItem('aurelia_auth') || localStorage.getItem('aurelia_user');
      if (auth) {
        const parsed = JSON.parse(auth);
        setCurrentUser(parsed);
        const value = String(parsed.role || '').toUpperCase();
        if (value === 'STUDENT' || value === 'ADMIN' || value === 'LECTURER') setRole(value);
        setApprovalStatus(String(parsed.approval_status || 'APPROVED').toUpperCase());
      }
    } catch {
      setCurrentUser(null);
    }
  }, [location.pathname]);

  const handleLogout = () => {
    localStorage.removeItem('academic_review_token');
    localStorage.removeItem('aurelia_token');
    localStorage.removeItem('aurelia_auth');
    localStorage.removeItem('aurelia_user');
    setHasToken(false);
    setCurrentUser(null);
    navigate('/login');
  };

  const lecturerNav = [
    { label: 'Classes', href: '/dashboard' },
    { label: 'History', href: '/history' },
  ];
  const studentNav = [
    { label: 'My team', href: '/student' },
    { label: 'Upload report', href: '/student/submit' },
    { label: 'My feedback', href: '/student/feedback' },
  ];
  const adminNav = [{ label: 'Approvals', href: '/admin' }];
  const lecturerApproved = role !== 'LECTURER' || approvalStatus === 'APPROVED';
  const navItems = role === 'STUDENT' ? studentNav : role === 'ADMIN' ? adminNav : lecturerApproved ? lecturerNav : [];
  const home = hasToken ? (role === 'STUDENT' ? '/student' : role === 'ADMIN' ? '/admin' : '/dashboard') : '/';

  return (
    <header className="fixed top-0 left-0 right-0 z-50 bg-black/80 backdrop-blur-xl border-b border-white/10 font-sans">
      <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between gap-4">
        <Link to={home} className="text-[15px] font-semibold tracking-tight text-white shrink-0">
          Aurelia<span className="font-normal text-white/50">.ai</span>
        </Link>
        {hasToken && (
          <nav className="flex items-center gap-1 overflow-x-auto">
            {navItems.map((item) => {
              const isActive = location.pathname === item.href || location.pathname.startsWith(item.href + '/');
              return (
                <Link
                  key={item.label}
                  to={item.href}
                  className={`text-xs px-3 py-1.5 rounded-md whitespace-nowrap ${
                    isActive ? 'bg-white/10 text-white font-medium border border-white/15' : 'text-[#9a9a9a] hover:text-white'
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        )}
        <div className="flex items-center gap-3 shrink-0">
          {hasToken ? (
            <>
              <span className="hidden sm:inline-block text-xs text-white/70 max-w-[160px] truncate">
                {currentUser?.name || currentUser?.email || 'Signed in'}
              </span>
              <button onClick={handleLogout} className="btn btn-ghost h-8 px-3 text-xs text-red-300 hover:text-red-200">
                Sign Out
              </button>
            </>
          ) : (
            <Link to="/login" className="btn btn-ghost h-8 px-3 text-xs">Sign In</Link>
          )}
        </div>
      </div>
    </header>
  );
}
