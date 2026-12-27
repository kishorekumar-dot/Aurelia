import { PageIntro, PublicLayout } from '../components/public/PublicLayout';

const ROWS = [
  ['Human lecturer reference', '0.250', '0.200', '0.222', '0.000'],
  ['Plain LLM, zero-shot', '0.125', '0.200', '0.154', '1.000'],
  ['LLM + guideline rules', '0.375', '0.600', '0.462', '0.000'],
  ['LLM + evidence retrieval', '0.000', '0.000', '0.000', '0.000'],
  ['AURELIA multi-agent', '0.002', '0.800', '0.004', '0.000'],
];

export default function Research() {
  return (
    <PublicLayout>
      <div className="max-w-6xl mx-auto px-5 sm:px-8 py-16 sm:py-20 space-y-12">
        <PageIntro
          kicker="Research notes"
          title="What the project is trying to show"
          lede="The working claim is narrow: academic review is safer when findings must be grounded, uncertainty is visible, and a lecturer publishes the result."
        />

        <section className="grid md:grid-cols-3 gap-4">
          <article className="rounded-xl border border-white/10 p-6">
            <h2 className="text-lg mb-2">Problem</h2>
            <p className="text-sm text-white/60 leading-relaxed">
              Lecturers repeat mechanical checks across many reports. Generic language models can also invent citations, page numbers, and confident advice.
            </p>
          </article>
          <article className="rounded-xl border border-white/10 p-6">
            <h2 className="text-lg mb-2">Approach</h2>
            <p className="text-sm text-white/60 leading-relaxed">
              Measure what can be measured. Require extracts for remaining findings. Escalate judgement calls. Publish only after lecturer review.
            </p>
          </article>
          <article className="rounded-xl border border-white/10 p-6">
            <h2 className="text-lg mb-2">Limit of the claim</h2>
            <p className="text-sm text-white/60 leading-relaxed">
              Grounding reduces fabricated evidence. It does not make the system an autonomous grader, and it does not remove the need for faculty oversight.
            </p>
          </article>
        </section>

        <section>
          <h2 className="text-2xl mb-3">Benchmark snapshot</h2>
          <p className="text-sm text-white/55 mb-5 leading-relaxed">
            Figures below come from the project’s EvaluAI run on a 4-report corpus, with 3 repeats per document. The corpus is small. Precision for the full AURELIA baseline is low in this snapshot, while unsupported-advice rate is 0. Read the table as a development measurement.
          </p>
          <div className="overflow-x-auto rounded-xl border border-white/10">
            <table className="w-full text-sm text-left">
              <thead className="text-white/45 text-xs uppercase tracking-wider">
                <tr className="border-b border-white/10">
                  <th className="px-4 py-3 font-medium">Baseline</th>
                  <th className="px-4 py-3 font-medium">Precision</th>
                  <th className="px-4 py-3 font-medium">Recall</th>
                  <th className="px-4 py-3 font-medium">F1</th>
                  <th className="px-4 py-3 font-medium">Unsupported rate</th>
                </tr>
              </thead>
              <tbody>
                {ROWS.map((row) => (
                  <tr key={row[0]} className="border-b border-white/5 text-white/75">
                    {row.map((cell, index) => (
                      <td key={`${row[0]}-${index}`} className="px-4 py-3 whitespace-nowrap">
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="rounded-xl border border-white/10 p-6 sm:p-8">
          <h2 className="text-2xl mb-4">Known limitations</h2>
          <ul className="space-y-3 text-sm text-white/60 leading-relaxed">
            <li>Complex multi-column PDFs can confuse reading order.</li>
            <li>Mathematical proofs are checked for structure more than formal correctness.</li>
            <li>Current rule packs are tuned for English academic conventions.</li>
            <li>The public demo video shows the class workflow. Full evaluation runs after a lecturer signs in.</li>
          </ul>
        </section>
      </div>
    </PublicLayout>
  );
}
