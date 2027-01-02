import { useEffect, useState, type FormEvent } from 'react';
import { AlertCircle, CheckCircle2, Database, ShieldCheck, UserPlus } from 'lucide-react';
import { api, ApiError, formatBytes, formatDate } from '../api';
import { Layout } from '../components/Layout';
import { Badge } from '../components/Badge';
import type { AuditVerifyResult, User } from '../types';

interface BackupItem {
  archive_name: string;
  size_bytes: number;
  modified_at: string;
  sha256: string | null;
}

export function AdminPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [backups, setBackups] = useState<BackupItem[]>([]);
  const [chain, setChain] = useState<AuditVerifyResult | null>(null);
  const [error, setError] = useState('');
  const [msg, setMsg] = useState('');

  const [invId, setInvId] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState('investigator');
  const [password, setPassword] = useState('');

  const load = async () => {
    try {
      setError('');
      const [uRes, bRes, aRes] = await Promise.all([
        api.get<{ investigators: User[] }>('/api/admin/investigators'),
        api.get<{ backups: BackupItem[] }>('/api/admin/backups'),
        api.get<AuditVerifyResult>('/api/audit/verify'),
      ]);
      setUsers(uRes.investigators);
      setBackups(bRes.backups);
      setChain(aRes);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load admin panel.');
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreateUser = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setMsg('');
    try {
      await api.post('/api/admin/investigators', {
        investigator_id: invId,
        full_name: fullName,
        role,
        password,
      });
      setInvId('');
      setFullName('');
      setPassword('');
      setMsg('Investigator account created successfully.');
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to create investigator.');
    }
  };

  const handleToggleActive = async (u: User) => {
    try {
      await api.patch(`/api/admin/investigators/${u.id}`, { is_active: !u.is_active });
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to update account.');
    }
  };

  const handleCreateBackup = async () => {
    setError('');
    setMsg('');
    try {
      const res = await api.post<{ backup: BackupItem }>('/api/admin/backups/create');
      setMsg(`Encrypted backup created: ${res.backup.archive_name}`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Backup failed (check DATA_ENCRYPTION_KEY in .env).');
    }
  };

  const inputCls =
    'w-full rounded-xl border border-[#332D35] bg-[#121013] px-3 py-2 text-sm text-[#E7D8C2] placeholder-[#7B6F75] outline-none focus:border-[#C78761]';

  return (
    <Layout>
      <div className="mb-6">
        <h1 className="text-3xl font-bold tracking-tight text-[#E7D8C2]">Administration</h1>
        <p className="mt-1 text-sm text-[#B0A4A9]">RBAC account management, audit integrity, and encrypted backups.</p>
      </div>

      {error && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-[#B77F7A]/40 bg-[#B77F7A]/15 px-4 py-3 text-sm text-[#D8A8A3]">
          <AlertCircle className="h-4 w-4 shrink-0" /> {error}
        </div>
      )}
      {msg && (
        <div className="mb-4 flex items-center gap-2 rounded-xl border border-[#A4B092]/40 bg-[#A4B092]/15 px-4 py-3 text-sm text-[#A4B092]">
          <CheckCircle2 className="h-4 w-4 shrink-0" /> {msg}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <div className="overflow-hidden rounded-2xl border border-[#332D35] bg-[#19161A]">
            <div className="border-b border-[#332D35] px-6 py-4">
              <h2 className="text-base font-semibold text-[#E7D8C2]">Authorized Investigators ({users.length})</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-[#332D35] bg-[#121013] text-xs uppercase text-[#B0A4A9]">
                  <tr>
                    <th className="px-6 py-3">ID</th>
                    <th className="px-4 py-3">Name</th>
                    <th className="px-4 py-3">Role</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-6 py-3 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#332D35]/60">
                  {users.map((u) => (
                    <tr key={u.id} className="hover:bg-[#221E24]/50">
                      <td className="px-6 py-3 font-mono text-xs text-[#C78761]">{u.investigator_id}</td>
                      <td className="px-4 py-3 text-[#E7D8C2]">{u.full_name}</td>
                      <td className="px-4 py-3"><Badge variant={u.role === 'admin' ? 'blue' : 'slate'}>{u.role}</Badge></td>
                      <td className="px-4 py-3">
                        <Badge variant={u.is_active ? 'emerald' : 'rose'}>{u.is_active ? 'Active' : 'Disabled'}</Badge>
                      </td>
                      <td className="px-6 py-3 text-right">
                        <button onClick={() => handleToggleActive(u)} className="rounded-lg border border-[#332D35] bg-[#221E24] px-2.5 py-1 text-xs text-[#D8CBB8] hover:bg-[#2D2730]">
                          {u.is_active ? 'Disable' : 'Enable'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
            <div className="mb-4 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Database className="h-5 w-5 text-[#C78761]" />
                <h2 className="text-base font-semibold text-[#E7D8C2]">Encrypted Backups</h2>
              </div>
              <button onClick={handleCreateBackup} className="rounded-xl bg-[#C78761] px-4 py-2 text-xs font-semibold text-white hover:bg-[#D49772]">
                Create Backup Now
              </button>
            </div>
            {backups.length === 0 ? (
              <p className="text-sm text-[#B0A4A9]">No encrypted backups found yet.</p>
            ) : (
              <div className="space-y-2">
                {backups.map((b) => (
                  <div key={b.archive_name} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#332D35] bg-[#121013] px-4 py-2.5 text-xs">
                    <span className="font-mono text-[#E7D8C2]">{b.archive_name}</span>
                    <span className="text-[#B0A4A9]">{formatBytes(b.size_bytes)} · {formatDate(b.modified_at)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="space-y-6">
          <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
            <div className="mb-3 flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-[#A4B092]" />
              <h2 className="text-base font-semibold text-[#E7D8C2]">Audit Chain Status</h2>
            </div>
            {chain ? (
              <div className="space-y-1 text-sm">
                <Badge variant={chain.valid ? 'emerald' : 'rose'}>{chain.valid ? 'Verified Intact' : 'Broken Chain'}</Badge>
                <p className="pt-1 text-xs text-[#B0A4A9]">Records checked: {chain.records_checked}</p>
                <p className="break-all font-mono text-[11px] text-[#7B6F75]">{chain.head_hash}</p>
              </div>
            ) : (
              <p className="text-sm text-[#B0A4A9]">Checking...</p>
            )}
          </div>

          <form onSubmit={handleCreateUser} className="space-y-3 rounded-2xl border border-[#332D35] bg-[#19161A] p-6">
            <div className="flex items-center gap-2">
              <UserPlus className="h-5 w-5 text-[#C78761]" />
              <h2 className="text-base font-semibold text-[#E7D8C2]">Add Investigator</h2>
            </div>
            <input required value={invId} onChange={(e) => setInvId(e.target.value)} placeholder="Investigator ID (e.g. INV-002)" className={`${inputCls} font-mono`} />
            <input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Full name" className={inputCls} />
            <select value={role} onChange={(e) => setRole(e.target.value)} className={inputCls}>
              <option value="investigator">Investigator</option>
              <option value="reviewer">Reviewer</option>
              <option value="admin">Administrator</option>
            </select>
            <input required type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Initial password (min 10 chars)" className={inputCls} />
            <button type="submit" className="w-full rounded-xl bg-[#C78761] py-2 text-sm font-semibold text-white hover:bg-[#D49772]">
              Create Account
            </button>
          </form>
        </div>
      </div>
    </Layout>
  );
}
