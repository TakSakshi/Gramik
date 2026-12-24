import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { BookmarkCheck, Eye, EyeOff, Lock, Mail, RotateCcw, Sprout, Trash2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const SAVED_CREDENTIALS_KEY = 'gramik_saved_credentials';

const DEFAULT_SAVED_CREDENTIALS = [
  { label: 'Admin Coordinator', email: 'admin@gramik.in', pass: 'admin123', badge: 'Admin' },
  { label: 'Rajesh Sharma', email: 'rajesh@gramik.in', pass: 'gramik123', badge: 'Agent' },
  { label: 'Priya Verma', email: 'priya@gramik.in', pass: 'gramik123', badge: 'Agent' },
];

function loadSavedCredentials() {
  try {
    const raw = localStorage.getItem(SAVED_CREDENTIALS_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed) && parsed.length > 0) {
        return parsed;
      }
    }
  } catch {
    // Ignore malformed localStorage entries and restore defaults
  }
  localStorage.setItem(SAVED_CREDENTIALS_KEY, JSON.stringify(DEFAULT_SAVED_CREDENTIALS));
  return DEFAULT_SAVED_CREDENTIALS;
}

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [savedAccounts, setSavedAccounts] = useState(() => loadSavedCredentials());
  const [email, setEmail] = useState(() => loadSavedCredentials()[0]?.email || 'admin@gramik.in');
  const [password, setPassword] = useState(() => loadSavedCredentials()[0]?.pass || 'admin123');
  const [rememberLocal, setRememberLocal] = useState(true);
  const [showSavedPass, setShowSavedPass] = useState(false);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    localStorage.setItem(SAVED_CREDENTIALS_KEY, JSON.stringify(savedAccounts));
  }, [savedAccounts]);

  const upsertSavedCredential = (acctEmail, acctPass, userMeta) => {
    const cleanEmail = acctEmail.trim().toLowerCase();
    const badge = userMeta?.role === 'admin' ? 'Admin' : 'Agent';
    const label = userMeta?.name || cleanEmail.split('@')[0];
    setSavedAccounts((prev) => {
      const existing = prev.find((item) => item.email.toLowerCase() === cleanEmail);
      const entry = {
        label: existing?.label || label,
        email: cleanEmail,
        pass: acctPass,
        badge: existing?.badge || badge,
      };
      const rest = prev.filter((item) => item.email.toLowerCase() !== cleanEmail);
      return [entry, ...rest].slice(0, 5);
    });
  };

  const removeSavedAccount = (targetEmail) => {
    setSavedAccounts((prev) => prev.filter((item) => item.email !== targetEmail));
  };

  const restoreDefaultAccounts = () => {
    setSavedAccounts(DEFAULT_SAVED_CREDENTIALS);
    setEmail(DEFAULT_SAVED_CREDENTIALS[0].email);
    setPassword(DEFAULT_SAVED_CREDENTIALS[0].pass);
  };

  const formatLoginError = (err) => {
    const status = err.response?.status;
    const detail = err.response?.data?.detail;
    if (detail) return detail;
    if (!err.response) {
      return 'Cannot reach backend API. Verify the backend server or VITE_API_URL.';
    }
    if (status === 404 || status === 405) {
      return `Backend API endpoint not found (HTTP ${status}). Deploy the FastAPI backend (Render) and set VITE_API_URL in Vercel.`;
    }
    if (status >= 500) {
      return `Backend server error (HTTP ${status}). Check DATABASE_URL and backend logs.`;
    }
    return 'Login failed. Please check credentials.';
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const user = await login(email, password);
      if (rememberLocal) {
        upsertSavedCredential(email, password, user);
      }
      navigate(user?.role === 'agent' ? '/agent-console' : '/');
    } catch (err) {
      setError(formatLoginError(err));
    } finally {
      setSubmitting(false);
    }
  };

  const quickSignIn = async (acct) => {
    setEmail(acct.email);
    setPassword(acct.pass);
    setError('');
    setSubmitting(true);
    try {
      const user = await login(acct.email, acct.pass);
      navigate(acct.badge === 'Agent' || user?.role === 'agent' ? '/agent-console' : '/');
    } catch (err) {
      setError(formatLoginError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-[#0f3d2e] via-[#134e3a] to-[#0a291f] p-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-2xl">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-600 text-white">
            <Sprout className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Gramik Price Intelligence</h1>
            <p className="text-xs text-slate-500">AI Price Clustering & Retailer Console</p>
          </div>
        </div>

        {error && (
          <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="login-email" className="mb-1.5 block text-sm font-medium text-slate-700">
              Email address
            </label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
              <input
                id="login-email"
                name="email"
                type="email"
                required
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-slate-300 py-2.5 pl-10 pr-3 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
          </div>

          <div>
            <label htmlFor="login-password" className="mb-1.5 block text-sm font-medium text-slate-700">
              Password
            </label>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
              <input
                id="login-password"
                name="password"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-300 py-2.5 pl-10 pr-3 text-sm focus:border-emerald-600 focus:outline-none focus:ring-2 focus:ring-emerald-600/20"
              />
            </div>
          </div>

          <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={rememberLocal}
              onChange={(e) => setRememberLocal(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500"
            />
            <span>Save credentials locally in this browser for quick sign-in</span>
          </label>

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-emerald-700 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-800 disabled:opacity-60"
          >
            {submitting ? 'Signing in...' : 'Sign in to Dashboard'}
          </button>
        </form>

        <div className="mt-6 border-t border-slate-200 pt-5">
          <div className="mb-2.5 flex items-center justify-between">
            <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <BookmarkCheck className="h-3.5 w-3.5 text-emerald-600" />
              Saved Credentials (Local)
            </p>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowSavedPass((prev) => !prev)}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-emerald-700"
                title={showSavedPass ? 'Hide passwords' : 'Show saved passwords'}
              >
                {showSavedPass ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
                {showSavedPass ? 'Hide' : 'Show'}
              </button>
              <button
                type="button"
                onClick={restoreDefaultAccounts}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-emerald-700"
                title="Restore 3 default accounts"
              >
                <RotateCcw className="h-3 w-3" />
                Reset
              </button>
            </div>
          </div>

          <div className="space-y-2">
            {savedAccounts.map((acct) => (
              <div
                key={acct.email}
                className="flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 transition hover:border-emerald-500 hover:bg-emerald-50/50"
              >
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => quickSignIn(acct)}
                  className="flex flex-1 items-center justify-between text-left text-xs"
                >
                  <div>
                    <div className="font-semibold text-slate-800">{acct.label}</div>
                    <div className="text-slate-500">
                      {acct.email}
                      {showSavedPass ? ` • ${acct.pass}` : ''}
                    </div>
                  </div>
                  <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 font-medium text-emerald-800">
                    {acct.badge}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => removeSavedAccount(acct.email)}
                  aria-label={`Remove ${acct.email}`}
                  className="rounded-lg p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
