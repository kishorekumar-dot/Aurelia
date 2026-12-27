const ALLOWED_EXTENSIONS = ['.pdf', '.docx'];
const MAX_BYTES = 25 * 1024 * 1024;

export function validateReportFile(file: File | null): string | null {
  if (!file) return 'Please choose a PDF or DOCX report.';
  const name = file.name.toLowerCase();
  const allowed = ALLOWED_EXTENSIONS.some((ext) => name.endsWith(ext));
  if (!allowed) return 'Only PDF and DOCX files are accepted.';
  if (file.size <= 0) return 'The selected file is empty.';
  if (file.size > MAX_BYTES) return 'File is larger than 25 MB.';
  return null;
}

export function titleFromFilename(filename: string): string {
  return filename.replace(/\.(pdf|docx)$/i, '').replace(/[_-]+/g, ' ').trim() || 'Student report';
}
