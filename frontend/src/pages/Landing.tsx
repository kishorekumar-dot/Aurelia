import { Link } from 'react-router-dom';
import { ParticleOrb3D } from '../components/ParticleOrb3D';
import { PublicLayout } from '../components/public/PublicLayout';
import { PipelineVideoDemo } from '../components/PipelineVideoDemo';

const BENEFITS = [
  {
    title: 'Findings stay attached to the manuscript',
    body: 'Comments are expected to quote the report. If the extract cannot be read, the item is marked insufficient.',
  },
  {
    title: 'Unsupported claims are easier to catch',
    body: 'Deterministic checks run first. Semantic findings still need evidence, and contradicted claims are held back.',
  },
  {
    title: 'Uncertainty is shown, not smoothed over',
    body: 'The review can say that confidence is low or that lecturer judgement is required.',
  },
  {
    title: 'Students see published feedback only',
    body: 'Raw analysis stays with the lecturer until it is approved. Students can then revise and resubmit.',
  },
];

export default function Landing() {
  return (
    <PublicLayout>
      <section className="relative overflow-hidden">
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none opacity-70">
          <ParticleOrb3D size={640} status="idle" />
        </div>
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_center,rgba(0,0,0,0.35)_0%,rgba(0,0,0,0.82)_62%,#000_100%)]" />
        <div className="relative z-10 max-w-4xl mx-auto px-5 sm:px-8 py-24 sm:py-32 text-center">
          <p className="inline-flex items-center rounded-full border border-white/15 px-3 py-1 text-xs text-white/70 mb-6">
            Evidence-grounded academic review
          </p>
          <h1 className="text-4xl sm:text-6xl font-medium tracking-tight leading-[1.12] mb-6">
            Review student reports with
            <span className="block font-serif italic font-normal text-white/80">evidence, not guesses.</span>
          </h1>
          <p className="text-base sm:text-lg text-white/60 max-w-2xl mx-auto leading-relaxed mb-8">
            AURELIA checks structure, formatting, citations, and claims against the manuscript. Uncertain findings stay visible. Lecturers decide what students receive.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3">
            <Link to="/demo" className="btn btn-hero-solid px-7">
              Watch the demo video
            </Link>
            <Link to="/how-it-works" className="btn btn-hero-ghost px-6">
              How it works
            </Link>
            <Link to="/login" className="btn btn-hero-ghost px-6">
              Sign in to review
            </Link>
          </div>
        </div>
      </section>

      <section className="max-w-5xl mx-auto px-5 sm:px-8 pb-8">
        <PipelineVideoDemo />
      </section>

      <section className="max-w-6xl mx-auto px-5 sm:px-8 py-16">
        <div className="max-w-2xl mb-10">
          <p className="text-[11px] font-mono tracking-[0.18em] uppercase text-white/45 mb-3">Why this workflow</p>
          <h2 className="text-3xl mb-3">Built to reduce unsupported review comments</h2>
          <p className="text-sm text-white/55 leading-relaxed">
            Generic language models can sound confident while inventing citations or page numbers. AURELIA treats the uploaded report as the source of truth and keeps the lecturer in the publication loop.
          </p>
        </div>
        <div className="grid sm:grid-cols-2 gap-4">
          {BENEFITS.map((item) => (
            <article key={item.title} className="rounded-xl border border-white/10 bg-white/[0.03] p-6">
              <h3 className="text-lg mb-2">{item.title}</h3>
              <p className="text-sm text-white/55 leading-relaxed">{item.body}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="max-w-6xl mx-auto px-5 sm:px-8 pb-20">
        <div className="rounded-2xl border border-white/15 p-8 sm:p-12 grid lg:grid-cols-[1.2fr_0.8fr] gap-8 items-center">
          <div>
            <h2 className="text-3xl mb-3">From submission to published feedback</h2>
            <p className="text-sm text-white/55 leading-relaxed mb-6">
              Student submits. Policy and parsers prepare the file. Analyzers propose findings. Evidence is checked. The lecturer reviews, then publishes.
            </p>
            <div className="flex flex-wrap gap-3">
              <Link to="/architecture" className="btn btn-ghost">
                View architecture
              </Link>
              <Link to="/research" className="btn btn-ghost">
                Read research notes
              </Link>
            </div>
          </div>
          <ol className="space-y-3 text-sm text-white/70">
            {['Submit report', 'Parse and check', 'Attach evidence', 'Lecturer publishes'].map((step, i) => (
              <li key={step} className="flex items-center gap-3 rounded-lg border border-white/10 px-4 py-3">
                <span className="font-mono text-white/35">0{i + 1}</span>
                {step}
              </li>
            ))}
          </ol>
        </div>
      </section>
    </PublicLayout>
  );
}
