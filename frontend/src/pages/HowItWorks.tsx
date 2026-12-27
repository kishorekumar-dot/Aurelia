import { Link } from 'react-router-dom';
import { PageIntro, PublicLayout } from '../components/public/PublicLayout';

const STEPS = [
  {
    n: '01',
    title: 'Student submits the report',
    body: 'A DOCX or PDF is uploaded against the lecturer’s rules and template. The file is treated as untrusted data.',
  },
  {
    n: '02',
    title: 'Policy is compiled',
    body: 'Lecturer instructions, templates, and rule packs become checks the review can actually run.',
  },
  {
    n: '03',
    title: 'The document is parsed',
    body: 'Headings, paragraphs, figures, tables, and references are extracted into a normalised document model.',
  },
  {
    n: '04',
    title: 'The orchestrator selects analyzers',
    body: 'Only the analyzers in the review scope run: format, structure, figures, tables, references, content, innovation, integrity, and consistency.',
  },
  {
    n: '05',
    title: 'Evidence is built and checked',
    body: 'Each finding must point to a real extract. If the location cannot be read, the finding is marked insufficient rather than filled in.',
  },
  {
    n: '06',
    title: 'Claims are routed by authority',
    body: 'Deterministic checks can be automatic. Semantic suggestions stay qualified. Academic judgement goes to the lecturer.',
  },
  {
    n: '07',
    title: 'The lecturer publishes feedback',
    body: 'Students see only approved items. They can revise and resubmit. Raw model output stays internal.',
  },
];

const GUARDS = [
  {
    title: 'Deterministic checks first',
    body: 'Margins, fonts, captions, and heading structure are measured from the file. A language model is not asked to invent those measurements.',
  },
  {
    title: 'Quotes before recommendations',
    body: 'A finding without a document extract is not treated as verified. Missing evidence is reported as missing.',
  },
  {
    title: 'Contradiction handling',
    body: 'If a claim says a section is absent and the parser found that heading, the claim is contradicted and held back.',
  },
  {
    title: 'Visible uncertainty',
    body: 'Low-confidence or incomplete findings stay labelled. The system can say that lecturer judgement is required.',
  },
];

export default function HowItWorks() {
  return (
    <PublicLayout>
      <div className="max-w-6xl mx-auto px-5 sm:px-8 py-16 sm:py-20 space-y-16">
        <PageIntro
          kicker="Workflow"
          title="How AURELIA reviews a report"
          lede="The pipeline is built to reduce unsupported comments. Analysis proposes findings with evidence. The lecturer remains the person who publishes feedback."
        />

        <ol className="grid gap-4">
          {STEPS.map((step) => (
            <li key={step.n} className="rounded-xl border border-white/10 bg-white/[0.03] p-6 sm:p-7 grid sm:grid-cols-[88px_1fr] gap-4">
              <span className="font-mono text-sm text-white/40">{step.n}</span>
              <div>
                <h2 className="text-xl text-white mb-2">{step.title}</h2>
                <p className="text-sm text-white/60 leading-relaxed">{step.body}</p>
              </div>
            </li>
          ))}
        </ol>

        <section>
          <h2 className="text-2xl mb-6">How unsupported comments are reduced</h2>
          <div className="grid sm:grid-cols-2 gap-4">
            {GUARDS.map((item) => (
              <article key={item.title} className="rounded-xl border border-white/10 p-6">
                <h3 className="text-lg mb-2">{item.title}</h3>
                <p className="text-sm text-white/60 leading-relaxed">{item.body}</p>
              </article>
            ))}
          </div>
        </section>

        <div className="rounded-2xl border border-white/15 p-8 sm:p-10 flex flex-col sm:flex-row sm:items-center justify-between gap-6">
          <div>
            <h2 className="text-2xl mb-2">Watch the demo video</h2>
            <p className="text-sm text-white/55">See the class, team, template, upload, and Evaluate steps in order.</p>
          </div>
          <Link to="/demo" className="btn btn-hero-solid px-6">
            Watch the demo video
          </Link>
        </div>
      </div>
    </PublicLayout>
  );
}
