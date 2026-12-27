import { useEffect, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { BrandMark } from './BrandMark';

const NAV = [
  { to: '/how-it-works', label: 'How it works' },
  { to: '/demo', label: 'Demo video' },
  { to: '/architecture', label: 'Architecture' },
  { to: '/research', label: 'Research' },
  { to: '/about', label: 'About' },
  { to: '/contact', label: 'Contact' },
];

export function PublicHeader() {
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [home, setHome] = useState('/dashboard');

  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    try {
      const token = localStorage.getItem('academic_review_token') || localStorage.getItem('aurelia_token');
      const raw = localStorage.getItem('aurelia_auth') || localStorage.getItem('aurelia_user');
      if (token && raw) {
        const user = JSON.parse(raw);
        setSignedIn(true);
        setHome(user.role === 'STUDENT' ? '/student' : user.role === 'ADMIN' ? '/admin' : '/dashboard');
      } else {
        setSignedIn(false);
      }
    } catch {
      setSignedIn(false);
    }
  }, [location.pathname]);

  useEffect(() => {
    document.body.classList.toggle('menu-open', open);
    return () => document.body.classList.remove('menu-open');
  }, [open]);

  return (
    <header className="sticky top-0 z-50 border-b border-white/10 bg-black/80 backdrop-blur-xl">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:z-50 focus:bg-white focus:text-black focus:px-3 focus:py-2">
        Skip to content
      </a>
      <div className="max-w-6xl mx-auto px-5 sm:px-8 h-16 flex items-center justify-between gap-4">
        <Link to="/" className="inline-flex items-center gap-2.5 text-[15.5px] font-semibold tracking-tight text-white" aria-label="Aurelia home">
          <BrandMark />
          <span>
            Aurelia<span className="font-normal text-white/50">.ai</span>
          </span>
        </Link>

        <nav className="hidden lg:flex items-center gap-1" aria-label="Primary">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `px-3 py-2 text-[13px] rounded-md transition-colors ${
                  isActive ? 'text-white bg-white/10' : 'text-white/65 hover:text-white'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          {signedIn ? (
            <Link to={home} className="btn btn-solid hidden sm:inline-flex">
              Open workspace
            </Link>
          ) : (
            <>
              <Link to="/login" className="btn btn-ghost hidden sm:inline-flex">
                Sign in
              </Link>
              <Link to="/register" className="btn btn-solid">
                Sign up
              </Link>
            </>
          )}
          <button
            type="button"
            className="lg:hidden w-10 h-10 rounded-md border border-white/20 flex flex-col items-center justify-center gap-1.5"
            aria-expanded={open}
            aria-label="Toggle navigation"
            onClick={() => setOpen((v) => !v)}
          >
            <span className={`w-4 h-0.5 bg-white transition-transform ${open ? 'rotate-45 translate-y-2' : ''}`} />
            <span className={`w-4 h-0.5 bg-white ${open ? 'opacity-0' : ''}`} />
            <span className={`w-4 h-0.5 bg-white transition-transform ${open ? '-rotate-45 -translate-y-2' : ''}`} />
          </button>
        </div>
      </div>

      {open && (
        <nav className="lg:hidden border-t border-white/10 px-5 py-4 flex flex-col gap-1 bg-black" aria-label="Mobile">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `px-3 py-3 rounded-md text-sm ${isActive ? 'bg-white/10 text-white' : 'text-white/75'}`
              }
            >
              {item.label}
            </NavLink>
          ))}
          {!signedIn && (
            <Link to="/login" className="px-3 py-3 text-sm text-white/75 sm:hidden">
              Sign in
            </Link>
          )}
        </nav>
      )}
    </header>
  );
}
