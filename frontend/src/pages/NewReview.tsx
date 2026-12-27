import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { api } from '../services/api';
import { titleFromFilename, validateReportFile } from '../utils/fileValidation';

export default function NewReview() {
  const navigate = useNavigate();
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const applyFile = (file: File | null) => {
    const problem = validateReportFile(file);
    if (problem) {
      setError(problem);
      setSelectedFile(null);
      return;
    }
    setError(null);
    setSelectedFile(file);
    if (file && !title.trim()) {
      setTitle(titleFromFilename(file.name));
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const problem = validateReportFile(selectedFile);
    if (problem || !selectedFile) {
      setError(problem);
      return;
    }
    setIsSubmitting(true);
    setError(null);

    try {
      const docResp = await api.uploadDocument(selectedFile, 'STUDENT_PAPER');
      const reviewResp = await api.createReview(
        docResp.id,
        title.trim() || titleFromFilename(selectedFile.name),
        'Student Submission',
        { runLlm: true },
      );
      navigate(`/reviews/${reviewResp.id}/live`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Review creation failed');
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      <div className="grain" aria-hidden="true" />
      <AureliaHeader />

      <main className="flex-1 max-w-3xl w-full mx-auto px-6 pt-24 pb-16 relative z-10">
        <div className="border-b border-white/10 pb-6 mb-8">
          <div className="badge mb-2">
            <span>Paper Upload</span>
          </div>
          <h1 className="text-3xl font-medium text-white tracking-tight">Upload a report</h1>
          <p className="text-sm text-white/55 mt-2">
            Choose a PDF or DOCX file. Title is optional.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="rounded-xl border border-white/15 bg-black/70 p-8 space-y-6">
          <div className="border border-dashed border-white/20 hover:border-white/50 p-10 text-center relative rounded-lg">
            <input
              type="file"
              accept=".pdf,.docx"
              onChange={(e) => applyFile(e.target.files?.[0] || null)}
              className="absolute inset-0 opacity-0 cursor-pointer w-full h-full"
            />
            <div className="text-sm text-white font-medium">
              {selectedFile ? selectedFile.name : 'Drop or choose a PDF / DOCX file'}
            </div>
            <div className="text-xs text-white/45 mt-1">Maximum size 25 MB</div>
          </div>

          <div>
            <label className="block text-xs uppercase tracking-wider text-white/50 mb-1.5">Title (optional)</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Filled from the file name if left blank"
              className="w-full bg-white/[0.03] border border-white/10 px-4 py-2.5 text-sm text-white focus:outline-none focus:border-white/40"
            />
          </div>

          {error && (
            <div className="p-3 border border-red-500/30 bg-red-500/10 text-xs text-red-300" role="alert">
              {error}
            </div>
          )}

          <button type="submit" disabled={isSubmitting} className="w-full btn btn-solid h-12 text-xs font-semibold tracking-wide uppercase">
            {isSubmitting ? 'Uploading and starting review...' : 'Start review'}
          </button>
        </form>
      </main>
    </div>
  );
}
