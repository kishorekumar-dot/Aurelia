import type { ReactNode } from 'react';
import { PublicFooter } from './PublicFooter';
import { PublicHeader } from './PublicHeader';

export function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      <div className="grain" aria-hidden="true" />
      <PublicHeader />
      <main id="main" className="flex-1 relative z-10">
        {children}
      </main>
      <div className="relative z-10">
        <PublicFooter />
      </div>
    </div>
  );
}

export function PageIntro({
  kicker,
  title,
  lede,
}: {
  kicker: string;
  title: string;
  lede: string;
}) {
  return (
    <div className="max-w-3xl">
      <p className="text-[11px] font-mono tracking-[0.18em] uppercase text-white/45 mb-3">{kicker}</p>
      <h1 className="text-3xl sm:text-5xl font-medium tracking-tight text-white mb-4">{title}</h1>
      <p className="text-base sm:text-lg text-white/60 leading-relaxed">{lede}</p>
    </div>
  );
}
