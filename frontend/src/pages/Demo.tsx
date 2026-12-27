import { PublicLayout, PageIntro } from '../components/public/PublicLayout';
import { PipelineVideoDemo } from '../components/PipelineVideoDemo';

export default function Demo() {
  return (
    <PublicLayout>
      <div className="max-w-5xl mx-auto px-5 sm:px-8 py-16 space-y-8">
        <PageIntro
          kicker="Demo video"
          title="How a class review works"
          lede="This recording follows the real workflow: create a class, add a team, upload the sample template, view the uploaded document, then click Evaluate."
        />
        <PipelineVideoDemo />
      </div>
    </PublicLayout>
  );
}
