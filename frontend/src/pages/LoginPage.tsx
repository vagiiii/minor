import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { AlertCircle, Eye, EyeOff, Lock, Shield, User } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { ApiError } from '../api';

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [investigatorId, setInvestigatorId] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    if (!investigatorId.trim() || !password) {
      setError('Please enter your Investigator ID and password.');
      return;
    }
    setSubmitting(true);
    try {
      await login(investigatorId.trim(), password);
      navigate('/cases');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to sign in. Check your connection.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center overflow-hidden bg-[#121013] px-4 py-12">
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 bg-[radial-gradient(ellipse_at_top,_rgba(199,135,97,0.12),_transparent_52%),radial-gradient(ellipse_at_bottom_right,_rgba(114,157,148,0.08),_transparent_50%)]"
      />
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.28 }}
        className="relative z-10 w-full max-w-md"
      >
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl border border-[#C78761]/45 bg-[#19161A] text-[#C78761] shadow-xl">
            <Shield className="h-7 w-7" />
          </div>
          <h1 className="font-display text-3xl font-semibold tracking-wide text-[#E7D8C2]">TRACE-DF</h1>
          <p className="mt-1.5 text-sm text-[#B0A4A9]">
            Digital Forensic Investigation Platform
          </p>
        </div>

        <div className="rounded-2xl border border-[#332D35] bg-[#19161A] p-8 shadow-2xl shadow-black/60">
          <h2 className="font-display text-xl font-semibold text-[#E7D8C2]">Investigator Sign In</h2>
          <p className="mt-1 text-sm text-[#B0A4A9]">Authenticate with your authorized credentials.</p>

          {error && (
            <div className="mt-5 flex items-start gap-2.5 rounded-xl border border-[#B77F7A]/45 bg-[#B77F7A]/15 px-4 py-3 text-sm text-[#D8A8A3]">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-5">
            <div>
              <label htmlFor="investigator_id" className="block text-sm font-medium text-[#D8CBB8]">
                Investigator ID
              </label>
              <div className="relative mt-1.5">
                <User className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#B0A4A9]" />
                <input
                  id="investigator_id"
                  type="text"
                  autoComplete="username"
                  value={investigatorId}
                  onChange={(e) => setInvestigatorId(e.target.value)}
                  placeholder="e.g. INV-001"
                  className="w-full rounded-xl border border-[#332D35] bg-[#121013] py-2.5 pl-10 pr-4 font-mono text-sm text-[#E7D8C2] placeholder-[#7B6F75] outline-none transition focus:border-[#C78761]"
                />
              </div>
            </div>

            <div>
              <label htmlFor="password" className="block text-sm font-medium text-[#D8CBB8]">
                Password
              </label>
              <div className="relative mt-1.5">
                <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#B0A4A9]" />
                <input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full rounded-xl border border-[#332D35] bg-[#121013] py-2.5 pl-10 pr-11 text-sm text-[#E7D8C2] placeholder-[#7B6F75] outline-none transition focus:border-[#C78761]"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 rounded-lg p-1 text-[#B0A4A9] hover:bg-[#221E24] hover:text-[#E7D8C2]"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-xl bg-[#C78761] py-2.5 text-sm font-semibold text-[#121013] transition hover:bg-[#D49772] active:scale-[0.99] disabled:opacity-60"
            >
              {submitting ? 'Authenticating...' : 'Sign In'}
            </button>
          </form>
        </div>

        <p className="mt-6 text-center text-xs text-[#7B6F75]">
          Authorized access only. All authentication and investigation events are recorded in a hash-chained audit log.
        </p>
      </motion.div>
    </div>
  );
}
