export function PipelineVideoDemo() {
  return (
    <section id="demo-video" className="rounded-2xl border border-white/15 overflow-hidden bg-[#07080f]">
      <div className="flex items-center justify-between px-5 py-3 border-b border-white/10">
        <span className="text-xs tracking-wider text-white/70">Aurelia demo video</span>
        <span className="text-xs text-white/45">Upload and evaluation</span>
      </div>
      <video
        className="w-full bg-black"
        controls
        playsInline
        preload="metadata"
        onLoadedMetadata={(event) => {
          if (event.currentTarget.currentTime < 1) event.currentTarget.currentTime = 8;
        }}
      >
        <source src="/upload-and-evaluate.webm" type="video/webm" />
        Your browser cannot play this video.
      </video>
      <p className="px-5 py-3 text-xs text-white/50 border-t border-white/10">
        The recording shows a lecturer creating a class, adding a team, uploading the sample template, a student uploading sample_paper.docx, and the lecturer clicking Evaluate.
      </p>
    </section>
  );
}
