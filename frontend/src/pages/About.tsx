import { Link } from 'react-router-dom';
import { PageIntro, PublicLayout } from '../components/public/PublicLayout';

const PRINCIPLES = [
  ['Lecturer authority', 'The system assists review. It does not replace academic judgement.'],
  ['No raw AI to students', 'Findings stay internal until a lecturer approves and publishes them.'],
  ['Evidence first', 'Important findings should point to the document and, where relevant, a rule.'],
  ['Deterministic before generative', 'Layout and structure checks use document processing. Models are used where interpretation is needed.'],
  ['Visible uncertainty', 'The review can say that evidence is insufficient.'],
  ['Configurable rules', 'Lecturers should be able to set rules and templates without changing code.'],
];

export default function About() {
  return (
    <PublicLayout>
      <div className="max-w-6xl mx-auto px-5 sm:px-8 py-16 sm:py-20 space-y-12">
        <PageIntro
          kicker="About"
          title="AURELIA is a lecturer-informed review workflow"
          lede="Academic Unified Review Engine for Lecturer-Informed Assessment. Students submit reports, analysis runs in the background, lecturers verify the results, and students receive only published feedback."
        />

        <section className="rounded-xl border border-white/10 p-6 sm:p-8">
          <h2 className="text-2xl mb-3">Who it is for</h2>
          <p className="text-sm text-white/60 leading-relaxed mb-4">
            The product is built for university project supervision: students submit dissertations and project reports, lecturers inspect evidence-backed findings, and administrators approve lecturer accounts.
          </p>
          <p className="text-sm text-white/60 leading-relaxed">
            The public pages on this site explain the workflow. The working review tools sit behind sign-in.
          </p>
        </section>

        <section>
          <h2 className="text-2xl mb-5">Design principles</h2>
          <div className="grid sm:grid-cols-2 gap-4">
            {PRINCIPLES.map(([title, body]) => (
              <article key={title} className="rounded-xl border border-white/10 p-5">
                <h3 className="mb-2">{title}</h3>
                <p className="text-sm text-white/55 leading-relaxed">{body}</p>
              </article>
            ))}
          </div>
        </section>

        <div className="flex flex-wrap gap-3">
          <Link to="/how-it-works" className="btn btn-hero-solid px-6">
            See the workflow
          </Link>
          <Link to="/contact" className="btn btn-hero-ghost px-6">
            Send feedback
          </Link>
        </div>
      </div>
    </PublicLayout>
  );
}
