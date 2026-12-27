import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AureliaHeader } from '../components/AureliaHeader';
import { api } from '../services/api';

interface AcademicClass {
  id: number;
  name: string;
  department?: string | null;
  academic_year?: string | null;
  template_filename?: string | null;
  team_count: number;
}

export default function Dashboard() {
  const navigate = useNavigate();
  const [classes, setClasses] = useState<AcademicClass[]>([]);
  const [loading, setLoading] = useState(true);
  const [name, setName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      setClasses(await api.getClasses());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not load classes.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, []);

  const createClass = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const created = await api.createClass({ name: name.trim() });
      setName('');
      navigate(`/classes/${created.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not create the class.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="min-h-screen bg-black text-white font-sans">
      <AureliaHeader />
      <main className="max-w-5xl mx-auto px-6 pt-24 pb-16 space-y-8">
        <div>
          <h1 className="text-3xl font-medium">Classes</h1>
          <p className="text-sm text-white/55 mt-2">Create a class, add teams, upload the sample template, then evaluate uploaded reports.</p>
        </div>

        <form onSubmit={createClass} className="rounded-xl border border-white/10 p-5 flex flex-col sm:flex-row gap-3">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Class name, for example CSE Final Year"
            className="flex-1 h-11 px-3 rounded-md bg-white/[0.04] border border-white/15 text-sm"
          />
          <button type="submit" disabled={saving} className="btn btn-solid h-11 px-5 text-xs uppercase tracking-wider">
            {saving ? 'Creating...' : 'Create class'}
          </button>
        </form>

        {error && <div className="text-sm text-red-300">{error}</div>}

        {loading ? (
          <p className="text-sm text-white/50">Loading classes...</p>
        ) : classes.length === 0 ? (
          <p className="text-sm text-white/50">No classes yet. Create one to start.</p>
        ) : (
          <div className="grid sm:grid-cols-2 gap-4">
            {classes.map((item) => (
              <Link key={item.id} to={`/classes/${item.id}`} className="rounded-xl border border-white/10 p-5 hover:border-white/30">
                <h2 className="text-lg">{item.name}</h2>
                <p className="text-xs text-white/50 mt-2">
                  {item.team_count} {item.team_count === 1 ? 'team' : 'teams'}
                  {item.template_filename ? ` · Template: ${item.template_filename}` : ' · No template yet'}
                </p>
              </Link>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
