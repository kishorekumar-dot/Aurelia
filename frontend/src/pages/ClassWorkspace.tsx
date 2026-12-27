import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { api } from '../services/api';

interface Team { id: number; name: string; member_count: number }
interface ClassDetail {
  id: number;
  name: string;
  template_id?: number | null;
  template_filename?: string | null;
  teams: Team[];
}
interface Member { student_id: number; student_name: string; student_email: string }
interface DirectoryStudent { id: number; full_name: string; email: string; is_member: boolean }
interface TeamDocument {
  id: number;
  title: string;
  filename: string;
  version: number;
  student_name: string;
  uploaded_at: string;
  document_id?: number | null;
  review_id?: number | null;
  review_status?: string | null;
  is_published?: boolean;
}

export default function ClassWorkspace() {
  const { classId, teamId } = useParams();
  const navigate = useNavigate();
  const [detail, setDetail] = useState<ClassDetail | null>(null);
  const [teamName, setTeamName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [directory, setDirectory] = useState<DirectoryStudent[]>([]);
  const [documents, setDocuments] = useState<TeamDocument[]>([]);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [studentQuery, setStudentQuery] = useState('');

  const loadClass = async () => {
    if (!classId) return;
    setDetail(await api.getClass(Number(classId)));
  };

  const loadTeam = async () => {
    if (!teamId) return;
    const [group, docs, dir] = await Promise.all([
      api.getGroup(Number(teamId)),
      api.getGroupSubmissions(Number(teamId)),
      api.getStudentsDirectory(Number(teamId)),
    ]);
    setMembers(group.members || []);
    setDocuments(docs);
    setDirectory(dir);
  };

  useEffect(() => {
    loadClass().catch((err: unknown) => setError(err instanceof Error ? err.message : 'Could not load class.'));
  }, [classId]);

  useEffect(() => {
    if (!teamId) return;
    loadTeam().catch((err: unknown) => setError(err instanceof Error ? err.message : 'Could not load team.'));
  }, [teamId]);

  const createTeam = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!classId || !teamName.trim()) return;
    try {
      await api.createTeam(Number(classId), teamName.trim());
      setTeamName('');
      await loadClass();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not add the team.');
    }
  };

  const uploadTemplate = async (file: File | undefined) => {
    if (!classId || !file) return;
    try {
      const result = await api.uploadClassTemplate(Number(classId), file);
      setNotice(result.message);
      await loadClass();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Template upload failed.');
    }
  };

  const addStudent = async (studentId: number) => {
    if (!teamId) return;
    try {
      await api.assignStudentToGroup(Number(teamId), studentId);
      await loadTeam();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not add the student.');
    }
  };

  const openDocument = async (documentId: number | null | undefined, filename: string) => {
    if (!documentId) {
      setError('This upload has no stored file.');
      return;
    }
    try {
      await api.downloadDocument(documentId, filename);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not open the document.');
    }
  };

  const evaluate = async (submissionId: number) => {
    if (!teamId) return;
    setBusyId(submissionId);
    setError(null);
    try {
      const result = await api.evaluateSubmission(Number(teamId), submissionId);
      navigate(`/reviews/${result.review_id}/live`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Evaluation could not start.');
    } finally {
      setBusyId(null);
    }
  };

  const team = detail?.teams.find((item) => String(item.id) === teamId);

  return (
    <div className="min-h-screen bg-black text-white font-sans">
      <AureliaHeader />
      <main className="max-w-5xl mx-auto px-6 pt-24 pb-16 space-y-8">
        <Link to={teamId ? `/classes/${classId}` : '/dashboard'} className="text-xs text-white/50 hover:text-white">
          ← {teamId ? detail?.name || 'Class' : 'All classes'}
        </Link>
        {error && <div className="text-sm text-red-300">{error}</div>}
        {notice && <div className="text-sm text-emerald-300">{notice}</div>}

        {!teamId && detail && (
          <>
            <div>
              <h1 className="text-3xl">{detail.name}</h1>
              <p className="text-sm text-white/55 mt-2">Upload the sample template, add teams, then open a team to see uploaded reports.</p>
            </div>

            <section className="rounded-xl border border-white/10 p-5 space-y-3">
              <h2 className="text-sm uppercase tracking-wider text-white/50">Sample template</h2>
              <p className="text-sm text-white/70">{detail.template_filename || 'No template uploaded yet.'}</p>
              <div className="flex flex-wrap gap-2">
                <label className="btn btn-ghost inline-flex cursor-pointer text-xs">
                  Upload template
                  <input type="file" accept=".pdf,.docx" className="hidden" onChange={(e) => void uploadTemplate(e.target.files?.[0])} />
                </label>
                {detail.template_id && detail.template_filename && (
                  <button type="button" className="btn btn-ghost text-xs" onClick={() => void openDocument(detail.template_id, detail.template_filename || 'template')}>
                    View template
                  </button>
                )}
              </div>
            </section>

            <section className="rounded-xl border border-white/10 p-5 space-y-4">
              <h2 className="text-sm uppercase tracking-wider text-white/50">Teams</h2>
              <form onSubmit={createTeam} className="flex gap-3">
                <input value={teamName} onChange={(e) => setTeamName(e.target.value)} placeholder="Team name" className="flex-1 h-10 px-3 rounded-md bg-white/[0.04] border border-white/15 text-sm" />
                <button className="btn btn-solid px-4 text-xs" type="submit">Add team</button>
              </form>
              <div className="space-y-2">
                {detail.teams.length === 0 && <p className="text-sm text-white/45">No teams yet.</p>}
                {detail.teams.map((item) => (
                  <Link key={item.id} to={`/classes/${classId}/teams/${item.id}`} className="flex justify-between rounded-lg border border-white/10 px-4 py-3 hover:border-white/30">
                    <span>{item.name}</span>
                    <span className="text-xs text-white/45">{item.member_count} student{item.member_count === 1 ? '' : 's'}</span>
                  </Link>
                ))}
              </div>
            </section>
          </>
        )}

        {teamId && (
          <>
            <div>
              <h1 className="text-3xl">{team?.name || 'Team'}</h1>
              <p className="text-sm text-white/55 mt-2">Add students, view uploaded documents, and start AI evaluation.</p>
            </div>

            <section className="rounded-xl border border-white/10 p-5 space-y-3">
              <h2 className="text-sm uppercase tracking-wider text-white/50">Students</h2>
              {members.length === 0 && <p className="text-sm text-white/45">No students in this team yet.</p>}
              {members.map((member) => (
                <div key={member.student_id} className="text-sm">{member.student_name} · {member.student_email}</div>
              ))}
              <div className="pt-3 border-t border-white/10 space-y-2">
                <input
                  value={studentQuery}
                  onChange={(e) => setStudentQuery(e.target.value)}
                  placeholder="Search students to add"
                  className="w-full h-9 px-3 rounded-md bg-white/[0.04] border border-white/15 text-xs"
                />
                {directory
                  .filter((student) => !student.is_member)
                  .filter((student) => {
                    const q = studentQuery.trim().toLowerCase();
                    if (!q) return true;
                    return `${student.full_name} ${student.email}`.toLowerCase().includes(q);
                  })
                  .map((student) => (
                    <button key={student.id} type="button" onClick={() => void addStudent(student.id)} className="block text-left text-xs text-white/70 hover:text-white">
                      + {student.full_name} ({student.email})
                    </button>
                  ))}
              </div>
            </section>

            <section className="rounded-xl border border-white/10 p-5 space-y-3">
              <h2 className="text-sm uppercase tracking-wider text-white/50">Uploaded documents</h2>
              {documents.length === 0 && <p className="text-sm text-white/45">No documents uploaded to this team yet.</p>}
              {documents.map((doc) => {
                const evaluated = ['LECTURER_REVIEW', 'COMPLETED', 'PUBLISHED', 'ANALYSIS_COMPLETE'].includes(String(doc.review_status || '').toUpperCase());
                const analysing = String(doc.review_status || '').toUpperCase() === 'ANALYZING';
                return (
                  <div key={doc.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-white/10 px-4 py-3">
                    <div>
                      <div className="text-sm">{doc.title}</div>
                      <div className="text-xs text-white/45">{doc.student_name} · {doc.filename} · v{doc.version}</div>
                    </div>
                    <div className="flex items-center gap-2">
                    <button type="button" className="btn btn-ghost text-xs" onClick={() => void openDocument(doc.document_id, doc.filename)}>
                      View document
                    </button>
                    {doc.review_id && (evaluated || doc.is_published) ? (
                      <Link to={`/reviews/${doc.review_id}`} className="btn btn-ghost text-xs">View evaluation</Link>
                    ) : (
                      <button type="button" disabled={busyId === doc.id || analysing} onClick={() => void evaluate(doc.id)} className="btn btn-solid text-xs px-4">
                        {analysing || busyId === doc.id ? 'Evaluating...' : 'Evaluate'}
                      </button>
                    )}
                    </div>
                  </div>
                );
              })}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
