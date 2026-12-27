import { useEffect, useRef, useState } from 'react';

const STEPS = [
  {
    title: 'Create a class',
    caption: 'The lecturer signs in and creates the class that will receive project reports.',
    screen: 'classes',
  },
  {
    title: 'Add teams',
    caption: 'Inside the class, the lecturer adds each project team and assigns the students.',
    screen: 'teams',
  },
  {
    title: 'Upload the sample template',
    caption: 'The approved sample template is uploaded once and stays attached to the class.',
    screen: 'template',
  },
  {
    title: 'View the uploaded document',
    caption: 'A student uploads the report into the team. The lecturer opens the team and sees the file.',
    screen: 'document',
  },
  {
    title: 'Click Evaluate',
    caption: 'The lecturer clicks Evaluate. Aurelia reads the uploaded document.',
    screen: 'evaluate',
  },
  {
    title: 'Read the interpretation',
    caption: 'The evaluation shows what the document is about, then the lecturer decides what to publish.',
    screen: 'report',
  },
] as const;

function Screen({ kind }: { kind: typeof STEPS[number]['screen'] }) {
  if (kind === 'classes') {
    return (
      <div className="space-y-3">
        <div className="text-lg">Classes</div>
        <div className="flex gap-2">
          <div className="flex-1 rounded-md border border-white/15 px-3 py-2 text-xs text-white/45">CSE Final Year</div>
          <div className="rounded-md bg-white text-black px-3 py-2 text-xs">Create class</div>
        </div>
        <div className="rounded-lg border border-white/15 px-3 py-3 text-sm">CSE Final Year · 1 team</div>
      </div>
    );
  }
  if (kind === 'teams') {
    return (
      <div className="space-y-3">
        <div className="text-lg">CSE Final Year</div>
        <div className="flex gap-2">
          <div className="flex-1 rounded-md border border-white/15 px-3 py-2 text-xs text-white/45">Team Aurelia</div>
          <div className="rounded-md bg-white text-black px-3 py-2 text-xs">Add team</div>
        </div>
        <div className="rounded-lg border border-white/15 px-3 py-3 text-sm">Alex Rivera added to Team Aurelia</div>
      </div>
    );
  }
  if (kind === 'template') {
    return (
      <div className="space-y-3">
        <div className="text-xs uppercase tracking-wider text-white/45">Sample template</div>
        <div className="rounded-lg border border-dashed border-white/20 px-3 py-6 text-center text-sm">sample_template.docx</div>
        <div className="text-xs text-emerald-300">Saved for this class</div>
      </div>
    );
  }
  if (kind === 'document') {
    return (
      <div className="space-y-3">
        <div className="text-lg">Team Aurelia</div>
        <div className="rounded-lg border border-white/15 px-3 py-3">
          <div className="text-sm">sample_paper.docx</div>
          <div className="text-xs text-white/45">Alex Rivera · uploaded</div>
        </div>
      </div>
    );
  }
  if (kind === 'evaluate') {
    return (
      <div className="space-y-3">
        <div className="rounded-lg border border-white/15 px-3 py-3 flex items-center justify-between">
          <div>
            <div className="text-sm">sample_paper.docx</div>
            <div className="text-xs text-white/45">Ready for evaluation</div>
          </div>
          <div className="rounded-md bg-white text-black px-3 py-1.5 text-xs">Evaluate</div>
        </div>
        <div className="text-xs text-white/55">Reading the uploaded document...</div>
      </div>
    );
  }
  return (
    <div className="space-y-2 text-sm">
      <div className="text-xs uppercase tracking-wider text-white/45">Document interpretation</div>
      <div>Title: A Novel Deep Learning Approach to Quantum Cryptography</div>
      <div className="text-white/70">The report describes QCryptNet, a detector that separates channel noise from eavesdropping.</div>
      <div className="rounded-md border border-white/15 px-3 py-2 text-xs">Publish feedback to student</div>
    </div>
  );
}

export function PipelineVideoDemo() {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [elapsed, setElapsed] = useState(0);
  const timer = useRef<number | null>(null);
  const step = STEPS[index];
  const duration = STEPS.length * 5;

  useEffect(() => {
    if (!playing) return;
    timer.current = window.setInterval(() => {
      setElapsed((value) => {
        const next = value + 0.25;
        if (next >= duration) {
          setIndex(0);
          return 0;
        }
        setIndex(Math.min(STEPS.length - 1, Math.floor(next / 5)));
        return next;
      });
    }, 250);
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
  }, [playing, duration]);

  const progress = Math.min(100, (elapsed / duration) * 100);

  return (
    <section id="demo-video" className="rounded-2xl border border-white/15 overflow-hidden bg-[#07080f]">
      <div className="flex items-center justify-between px-5 py-3 border-b border-white/10">
        <span className="text-xs tracking-wider text-white/70">Aurelia demo video</span>
        <span className="text-xs text-white/45">{Math.floor(elapsed)}s / {duration}s</span>
      </div>
      <div className="bg-black px-4 sm:px-8 py-6">
        <div className="rounded-xl border border-white/10 overflow-hidden">
          <div className="h-8 bg-white/[0.04] border-b border-white/10 flex items-center gap-1.5 px-3">
            <span className="w-2 h-2 rounded-full bg-white/25" />
            <span className="w-2 h-2 rounded-full bg-white/25" />
            <span className="w-2 h-2 rounded-full bg-white/25" />
            <span className="ml-3 text-[11px] text-white/40">aurelia.ai / classes</span>
          </div>
          <div className="grid lg:grid-cols-[0.9fr_1.1fr] gap-6 p-5 sm:p-6 min-h-[280px]">
            <div>
              <p className="text-xs uppercase tracking-widest text-white/40 mb-3">Step {index + 1} of {STEPS.length}</p>
              <h3 className="text-2xl mb-3">{step.title}</h3>
              <p className="text-sm text-white/60 leading-relaxed">{step.caption}</p>
            </div>
            <div className="rounded-xl border border-white/10 bg-[#050508] p-5">
              <Screen kind={step.screen} />
            </div>
          </div>
        </div>
      </div>
      <div className="px-5 py-4 border-t border-white/10 space-y-3">
        <div className="h-1.5 rounded-full bg-white/10 overflow-hidden">
          <div className="h-full bg-white/80 transition-[width] duration-200" style={{ width: `${progress}%` }} />
        </div>
        <div className="flex items-center gap-3">
          <button type="button" className="btn btn-ghost text-xs" onClick={() => setPlaying((value) => !value)}>
            {playing ? 'Pause' : 'Play'}
          </button>
          <button
            type="button"
            className="btn btn-ghost text-xs"
            onClick={() => { setIndex(0); setElapsed(0); setPlaying(true); }}
          >
            Restart
          </button>
        </div>
      </div>
    </section>
  );
}
