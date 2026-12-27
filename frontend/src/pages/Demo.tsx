import { PublicLayout, PageIntro } from '../components/public/PublicLayout';
import { PipelineVideoDemo } from '../components/PipelineVideoDemo';

export default function Demo() {
  return (
    <PublicLayout>
      <div className="max-w-5xl mx-auto px-5 sm:px-8 py-16 space-y-8">
        <PageIntro
          kicker="Demo video"
          title="How a class review works"
          lede="The video follows the real workflow: create a class, add teams, upload the sample template, view the uploaded document, then click Evaluate."
        />
        <PipelineVideoDemo />
      </div>
    </PublicLayout>
  );
}
