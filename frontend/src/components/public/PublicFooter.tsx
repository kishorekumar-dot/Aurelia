import { Link } from 'react-router-dom';
import { BrandMark } from './BrandMark';

export function PublicFooter() {
  return (
    <footer className="border-t border-white/10 mt-auto">
      <div className="max-w-6xl mx-auto px-5 sm:px-8 py-12 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-10">
        <div className="space-y-3">
          <Link to="/" className="inline-flex items-center gap-2 text-white font-medium">
            <BrandMark className="w-4 h-4" />
            Aurelia
          </Link>
          <p className="text-sm text-white/50 leading-relaxed">
            Evidence-grounded academic review. Students submit. Analysis proposes. Lecturers decide.
          </p>
        </div>
        <div>
          <h2 className="text-xs uppercase tracking-widest text-white/40 mb-3">Product</h2>
          <ul className="space-y-2 text-sm text-white/65">
            <li><Link to="/how-it-works" className="hover:text-white">How it works</Link></li>
            <li><Link to="/demo" className="hover:text-white">Demo video</Link></li>
            <li><Link to="/architecture" className="hover:text-white">Architecture</Link></li>
            <li><Link to="/login" className="hover:text-white">Sign in</Link></li>
          </ul>
        </div>
        <div>
          <h2 className="text-xs uppercase tracking-widest text-white/40 mb-3">Project</h2>
          <ul className="space-y-2 text-sm text-white/65">
            <li><Link to="/research" className="hover:text-white">Research notes</Link></li>
            <li><Link to="/about" className="hover:text-white">About</Link></li>
            <li><Link to="/contact" className="hover:text-white">Contact</Link></li>
            <li><Link to="/register" className="hover:text-white">Create an account</Link></li>
          </ul>
        </div>
        <div>
          <h2 className="text-xs uppercase tracking-widest text-white/40 mb-3">Principles</h2>
          <ul className="space-y-2 text-sm text-white/50">
            <li>No fabricated evidence</li>
            <li>Uncertainty stays visible</li>
            <li>Lecturer publishes feedback</li>
          </ul>
        </div>
      </div>
      <div className="border-t border-white/10 py-5 text-center text-xs text-white/35">
        © {new Date().getFullYear()} AURELIA · Academic Unified Review Engine
      </div>
    </footer>
  );
}
