import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { AlertCircle, ArrowRight, Calendar, FolderOpen, Plus, Search, User } from 'lucide-react';
import { api, ApiError, formatDate } from '../api';
import { Layout } from '../components/Layout';
import { StatusBadge } from '../components/Badge';
import { Modal } from '../components/Modal';
import type { CaseItem } from '../types';

export function CasesPage() {
  const navigate = useNavigate();
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');

  const [createOpen, setCreateOpen] = useState(false);
  const [caseName, setCaseName] = useState('');
  const [victimName, setVictimName] = useState('');
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState('');

  const loadCases = async () => {
    try {
      setError('');
      const res = await api.get<{ cases: CaseItem[] }>('/api/cases');
      setCases(res.cases);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load cases.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCases();
  }, []);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setCreateError('');
    if (!caseName.trim() || !victimName.trim()) {
      setCreateError('Please enter both Case Name and Victim Name.');
      return;
    }
    setCreating(true);
    try {
      const res = await api.post<{ case: CaseItem }>('/api/cases', {
        name: caseName.trim(),
        victim_name: victimName.trim(),
      });
      setCreateOpen(false);
      setCaseName('');
      setVictimName('');
      navigate(`/cases/${res.case.id}`);
    } catch (err) {
      setCreateError(err instanceof ApiError ? err.message : 'Unable to create case.');
    } finally {
      setCreating(false);
    }
  };

  const filtered = cases.filter((c) => {
    const q = query.trim().toLowerCase();
    if (!q) return true;
    return (
      c.name.toLowerCase().includes(q) ||
      c.case_code.toLowerCase().includes(q) ||
      c.victim_name.toLowerCase().includes(q)
    );
  });

  return (
    <Layout>
      <div className="mb-8 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-[#E7D8C2]">My Cases</h1>
          <p className="mt-1 text-sm text-[#B0A4A9]">Select an authorized investigation or open a new case file.</p>
        </div>
        <button
          onClick={() => setCreateOpen(true)}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#C78761] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-[#D49772] active:scale-[0.98]"
        >
          <Plus className="h-4 w-4" />
          Create Case
        </button>
      </div>

      {cases.length > 0 && (
        <div className="relative mb-6 max-w-md">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#B0A4A9]" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by case name, ID, or victim..."
            className="w-full rounded-xl border border-[#332D35] bg-[#19161A] py-2.5 pl-10 pr-4 text-sm text-[#E7D8C2] placeholder-[#7B6F75] outline-none focus:border-[#C78761]"
          />
        </div>
      )}

      {error && (
        <div className="mb-6 flex items-center gap-2 rounded-xl border border-[#B77F7A]/40 bg-[#B77F7A]/15 px-4 py-3 text-sm text-[#D8A8A3]">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((n) => (
            <div key={n} className="h-48 animate-pulse rounded-2xl border border-[#332D35] bg-[#19161A] p-6" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#332D35] bg-[#19161A] px-6 py-16 text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-[#221E24] text-[#B0A4A9]">
            <FolderOpen className="h-6 w-6" />
          </div>
          <h3 className="text-lg font-semibold text-[#E7D8C2]">
            {cases.length === 0 ? 'No cases yet' : 'No matching cases'}
          </h3>
          <p className="mx-auto mt-1 max-w-md text-sm text-[#B0A4A9]">
            {cases.length === 0
              ? 'Create your first investigation case to begin uploading evidence, extracting metadata, and analyzing forensic indicators.'
              : 'Try adjusting your search filter.'}
          </p>
        </div>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {filtered.map((c, idx) => (
            <motion.button
              key={c.id}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2, delay: Math.min(idx * 0.03, 0.25) }}
              onClick={() => navigate(`/cases/${c.id}`)}
              className="group flex flex-col justify-between rounded-2xl border border-[#332D35] bg-[#19161A] p-6 text-left transition hover:border-[#C78761] hover:bg-[#221E24]"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <span className="font-mono text-xs text-[#C78761]">{c.case_code}</span>
                  <StatusBadge status={c.status} />
                </div>
                <h2 className="mt-3 text-lg font-semibold text-[#E7D8C2] group-hover:text-[#C78761]">{c.name}</h2>
                <div className="mt-3 space-y-1.5 text-sm text-[#B0A4A9]">
                  <div className="flex items-center gap-2">
                    <User className="h-4 w-4 text-[#7B6F75]" />
                    <span>Victim: {c.victim_name}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Calendar className="h-4 w-4 text-[#7B6F75]" />
                    <span>{formatDate(c.created_at)}</span>
                  </div>
                </div>
                {c.status === 'CLOSED' && c.final_outcome && (
                  <div className="mt-3 rounded-lg border border-[#C78761]/30 bg-[#C78761]/10 px-2.5 py-1.5 text-[11px] text-[#C78761]">
                    Outcome: {c.final_outcome}
                  </div>
                )}
              </div>

              <div className="mt-5 flex items-center justify-between border-t border-[#332D35]/80 pt-4 text-xs text-[#B0A4A9]">
                <div className="flex gap-4">
                  <span><strong className="text-[#E7D8C2]">{c.evidence_count ?? 0}</strong> evidence</span>
                  <span><strong className="text-[#E7D8C2]">{c.indicator_count ?? 0}</strong> indicators</span>
                </div>
                <span className="inline-flex items-center gap-1 font-medium text-[#C78761] transition group-hover:translate-x-0.5">
                  Open <ArrowRight className="h-3.5 w-3.5" />
                </span>
              </div>
            </motion.button>
          ))}
        </div>
      )}

      <Modal open={createOpen} title="Create New Case" onClose={() => setCreateOpen(false)}>
        <form onSubmit={handleCreate} className="space-y-4">
          <p className="text-sm text-[#B0A4A9]">
            Case ID, server timestamp, and initial status (OPEN) are generated automatically.
          </p>
          {createError && (
            <div className="rounded-lg border border-[#B77F7A]/40 bg-[#B77F7A]/15 px-3 py-2 text-sm text-[#D8A8A3]">
              {createError}
            </div>
          )}
          <div>
            <label htmlFor="case_name" className="block text-sm font-medium text-[#D8CBB8]">Case Name</label>
            <input
              id="case_name"
              type="text"
              required
              value={caseName}
              onChange={(e) => setCaseName(e.target.value)}
              placeholder="e.g. Harbor Warehouse Intrusion"
              className="mt-1.5 w-full rounded-xl border border-[#332D35] bg-[#121013] px-3.5 py-2.5 text-sm text-[#E7D8C2] outline-none focus:border-[#C78761]"
            />
          </div>
          <div>
            <label htmlFor="victim_name" className="block text-sm font-medium text-[#D8CBB8]">Victim Name</label>
            <input
              id="victim_name"
              type="text"
              required
              value={victimName}
              onChange={(e) => setVictimName(e.target.value)}
              placeholder="e.g. John Doe"
              className="mt-1.5 w-full rounded-xl border border-[#332D35] bg-[#121013] px-3.5 py-2.5 text-sm text-[#E7D8C2] outline-none focus:border-[#C78761]"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setCreateOpen(false)} className="rounded-xl border border-[#332D35] bg-[#221E24] px-4 py-2 text-sm text-[#D8CBB8]">
              Cancel
            </button>
            <button type="submit" disabled={creating} className="rounded-xl bg-[#C78761] px-5 py-2 text-sm font-semibold text-white hover:bg-[#D49772] disabled:opacity-60">
              {creating ? 'Creating...' : 'Create & Open Case'}
            </button>
          </div>
        </form>
      </Modal>
    </Layout>
  );
}
