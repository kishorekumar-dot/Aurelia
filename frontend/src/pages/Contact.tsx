import { useState, type FormEvent } from 'react';
import { PageIntro, PublicLayout } from '../components/public/PublicLayout';

export default function Contact() {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState('Lecturer');
  const [message, setMessage] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!name.trim() || !email.trim() || !message.trim()) {
      setError('Name, email, and message are required.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Enter a valid email address.');
      return;
    }
    const entry = {
      name: name.trim(),
      email: email.trim(),
      role,
      message: message.trim(),
      at: new Date().toISOString(),
    };
    const existing = JSON.parse(localStorage.getItem('aurelia_feedback') || '[]');
    localStorage.setItem('aurelia_feedback', JSON.stringify([entry, ...existing].slice(0, 20)));
    setSent(true);
  };

  return (
    <PublicLayout>
      <div className="max-w-3xl mx-auto px-5 sm:px-8 py-16 sm:py-20 space-y-8">
        <PageIntro
          kicker="Contact"
          title="Feedback on the review workflow"
          lede="Use this form for pilot questions, missing pages, or review comments. Messages are stored in this browser so you can confirm they were recorded."
        />

        {sent ? (
          <div className="rounded-xl border border-white/15 p-6">
            <h2 className="text-xl mb-2">Feedback recorded</h2>
            <p className="text-sm text-white/60 leading-relaxed">
              Thank you, {name.trim()}. This demo site keeps the note in local browser storage. It is not emailed to a university office.
            </p>
          </div>
        ) : (
          <form onSubmit={onSubmit} className="rounded-xl border border-white/10 p-6 space-y-4">
            <Field label="Name" value={name} onChange={setName} />
            <Field label="Email" value={email} onChange={setEmail} type="email" />
            <label className="block text-sm">
              <span className="block text-white/50 mb-1.5">Role</span>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value)}
                className="w-full h-11 rounded-md bg-white/[0.04] border border-white/15 px-3 text-white"
              >
                <option>Lecturer</option>
                <option>Student</option>
                <option>Administrator</option>
                <option>Other</option>
              </select>
            </label>
            <label className="block text-sm">
              <span className="block text-white/50 mb-1.5">Message</span>
              <textarea
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                rows={6}
                className="w-full rounded-md bg-white/[0.04] border border-white/15 p-3 text-white"
              />
            </label>
            {error && <p className="text-sm text-red-300">{error}</p>}
            <button type="submit" className="btn btn-hero-solid px-6">
              Save feedback
            </button>
          </form>
        )}
      </div>
    </PublicLayout>
  );
}

function Field({
  label,
  value,
  onChange,
  type = 'text',
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: string;
}) {
  return (
    <label className="block text-sm">
      <span className="block text-white/50 mb-1.5">{label}</span>
      <input
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full h-11 rounded-md bg-white/[0.04] border border-white/15 px-3 text-white"
      />
    </label>
  );
}
