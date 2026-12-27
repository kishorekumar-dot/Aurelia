import { PageIntro, PublicLayout } from '../components/public/PublicLayout';

const LAYERS = [
  { name: 'Web app', detail: 'React, TypeScript, and Vite. Public pages explain the product. Signed-in routes serve lecturers, students, and admins.' },
  { name: 'API', detail: 'FastAPI handles authentication, uploads, reviews, findings, reports, and publication.' },
  { name: 'Document layer', detail: 'DOCX and PDF parsers produce a normalised element model. Deterministic checks run before any language-model call.' },
  { name: 'Orchestrator', detail: 'Selects only the analyzers in scope and records analyzer status if a stage fails.' },
  { name: 'Evidence and authority', detail: 'Findings are tied to extracts, checked for sufficiency, classified, and routed to automatic, qualified, or lecturer authority.' },
  { name: 'Publication', detail: 'Student reports include only lecturer-approved items. Exports can be produced for lecturer or student audiences.' },
];

const ANALYZERS = [
  ['Format', 'Fonts, spacing, and other measurable layout rules.'],
  ['Structure', 'Required sections, heading order, and document organisation.'],
  ['Figures', 'Figure presence, captions, and references in the text.'],
  ['Tables', 'Table presence, captions, and nearby discussion.'],
  ['References', 'Citation markers, reference lists, and consistency between them.'],
  ['Content', 'Semantic review of claims, with evidence required before a finding is kept.'],
  ['Innovation', 'Novelty comments that stay with the lecturer when judgement is required.'],
  ['Integrity', 'Unsupported or inconsistent statements, including prompt-injection text treated as ordinary content.'],
  ['Consistency', 'Cross-checks between sections, such as abstract claims versus reported results.'],
];

export default function Architecture() {
  return (
    <PublicLayout>
      <div className="max-w-6xl mx-auto px-5 sm:px-8 py-16 sm:py-20 space-y-14">
        <PageIntro
          kicker="System design"
          title="Architecture and hallucination controls"
          lede="AURELIA is a review workflow with an orchestrator and specialised analyzers. The research contribution is the evidence and authority layer that sits above parsing and model calls."
        />

        <section className="grid gap-3">
          {LAYERS.map((layer, index) => (
            <article key={layer.name} className="rounded-xl border border-white/10 p-5 sm:p-6 grid sm:grid-cols-[140px_1fr] gap-3">
              <div>
                <p className="font-mono text-xs text-white/35">0{index + 1}</p>
                <h2 className="text-lg">{layer.name}</h2>
              </div>
              <p className="text-sm text-white/60 leading-relaxed">{layer.detail}</p>
            </article>
          ))}
        </section>

        <section>
          <h2 className="text-2xl mb-5">Specialised analyzers</h2>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {ANALYZERS.map(([name, detail]) => (
              <article key={name} className="rounded-xl border border-white/10 p-5">
                <h3 className="mb-2">{name}</h3>
                <p className="text-sm text-white/55 leading-relaxed">{detail}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-white/10 p-6 sm:p-8">
          <h2 className="text-2xl mb-4">What happens when evidence is weak</h2>
          <ul className="space-y-3 text-sm text-white/60 leading-relaxed">
            <li>A failed analyzer is reported as failed. The review does not invent a replacement finding.</li>
            <li>If a language-model provider is unavailable, AI-dependent checks degrade and the warning stays on the review.</li>
            <li>Unread locations become location unavailable. They are not replaced with guessed page numbers.</li>
            <li>Students never receive unpublished model output.</li>
          </ul>
        </section>
      </div>
    </PublicLayout>
  );
}
