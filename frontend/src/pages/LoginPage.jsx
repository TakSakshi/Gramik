import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lock, Mail, Sprout } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const DEMO_ACCOUNTS = [
  { label: 'Admin Coordinator', email: 'admin@gramik.in', pass: 'admin123', badge: 'Admin' },
  { label: 'Rajesh Sharma', email: 'rajesh@gramik.in', pass: 'gramik123', badge: 'Agent' },
  { label: 'Priya Verma', email: 'priya@gramik.in', pass: 'gramik123', badge: 'Agent' },
];

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('admin@gramik.in');
  const [password, setPassword] = useState('admin123');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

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
      await login(email, password);
      navigate('/');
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
      await login(acct.email, acct.pass);
      navigate(acct.badge === 'Agent' ? '/agent-console' : '/');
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

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-emerald-700 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-800 disabled:opacity-60"
          >
            {submitting ? 'Signing in...' : 'Sign in to Dashboard'}
          </button>
        </form>

        <div className="mt-6 border-t border-slate-200 pt-5">
          <p className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
            Quick Demo Sign-In
          </p>
          <div className="space-y-2">
            {DEMO_ACCOUNTS.map((acct) => (
              <button
                key={acct.email}
                type="button"
                disabled={submitting}
                onClick={() => quickSignIn(acct)}
                className="flex w-full items-center justify-between rounded-xl border border-slate-200 px-3.5 py-2 text-left text-xs transition hover:border-emerald-500 hover:bg-emerald-50/50"
              >
                <div>
                  <div className="font-semibold text-slate-800">{acct.label}</div>
                  <div className="text-slate-500">{acct.email}</div>
                </div>
                <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 font-medium text-emerald-800">
                  {acct.badge}
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
