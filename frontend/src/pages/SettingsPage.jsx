import { useCallback, useEffect, useState } from 'react';
import { CheckCircle, Save, ShieldCheck } from 'lucide-react';
import api from '../api/client';

export default function SettingsPage() {
  const [config, setConfig] = useState(null);
  const [agents, setAgents] = useState([]);
  const [saving, setSaving] = useState(false);
  const [savedBanner, setSavedBanner] = useState('');

  const loadData = useCallback(async () => {
    const [sRes, aRes] = await Promise.all([api.get('/api/settings'), api.get('/api/agents')]);
    setConfig(sRes.data);
    setAgents(aRes.data || []);
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setSavedBanner('');
    try {
      const res = await api.put('/api/settings', {
        price_simulator_interval_minutes: Number(config.price_simulator_interval_minutes),
        price_alert_threshold_percent: Number(config.price_alert_threshold_percent),
        clustering_default_k: Number(config.clustering_default_k),
        clustering_random_state: Number(config.clustering_random_state),
        messaging_provider: config.messaging_provider,
        auto_assign_agent: Boolean(config.auto_assign_agent),
        whatsapp_alert_recipients: config.whatsapp_alert_recipients || '',
        twilio_only_broadcast_group: Boolean(config.twilio_only_broadcast_group),
      });
      setConfig(res.data);
      setSavedBanner('System configuration updated and persisted to PostgreSQL.');
    } finally {
      setSaving(false);
    }
  };

  const toggleAgentActive = async (ag) => {
    await api.patch(`/api/agents/${ag.id}`, { active: !ag.active });
    await loadData();
  };

  if (!config) {
    return <div className="p-6 text-sm text-slate-500">Loading system settings...</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Settings & System Configuration</h1>
        <p className="text-sm text-slate-500">
          Configure simulator cadence, alert thresholds, K-Means parameters, and WhatsApp provider
        </p>
      </div>

      {savedBanner && (
        <div role="status" className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-900">
          <CheckCircle className="h-4 w-4" /> {savedBanner}
        </div>
      )}

      <form onSubmit={handleSave} className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="space-y-4 rounded-xl border border-emerald-900/10 bg-white p-6 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Price Simulator & Clustering</h2>

          <div>
            <label htmlFor="cfg-interval" className="mb-1 block text-xs font-medium text-slate-700">
              Price Simulator Interval (Minutes)
            </label>
            <input
              id="cfg-interval"
              type="number"
              min="1"
              max="1440"
              value={config.price_simulator_interval_minutes}
              onChange={(e) => setConfig({ ...config, price_simulator_interval_minutes: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label htmlFor="cfg-threshold" className="mb-1 block text-xs font-medium text-slate-700">
              Alert Percentage Threshold (%)
            </label>
            <input
              id="cfg-threshold"
              type="number"
              step="0.1"
              min="0.1"
              max="50"
              value={config.price_alert_threshold_percent}
              onChange={(e) => setConfig({ ...config, price_alert_threshold_percent: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="cfg-k" className="mb-1 block text-xs font-medium text-slate-700">
                Clustering Default K
              </label>
              <input
                id="cfg-k"
                type="number"
                min="1"
                max="10"
                value={config.clustering_default_k}
                onChange={(e) => setConfig({ ...config, clustering_default_k: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="cfg-seed" className="mb-1 block text-xs font-medium text-slate-700">
                Random State Seed
              </label>
              <input
                id="cfg-seed"
                type="number"
                min="0"
                value={config.clustering_random_state}
                onChange={(e) => setConfig({ ...config, clustering_random_state: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>

          <div className="flex items-center gap-2 pt-1">
            <input
              id="cfg-auto-agent"
              type="checkbox"
              checked={Boolean(config.auto_assign_agent)}
              onChange={(e) => setConfig({ ...config, auto_assign_agent: e.target.checked })}
              className="h-4 w-4 accent-emerald-700"
            />
            <label htmlFor="cfg-auto-agent" className="text-sm text-slate-700">
              Automatically route conversations to least-loaded active agent when cluster agent is offline
            </label>
          </div>
        </div>

        <div className="space-y-4 rounded-xl border border-emerald-900/10 bg-white p-6 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">WhatsApp Messaging Provider</h2>

          <div>
            <label htmlFor="cfg-provider" className="mb-1 block text-xs font-medium text-slate-700">
              Active Provider
            </label>
            <select
              id="cfg-provider"
              value={config.messaging_provider}
              onChange={(e) => setConfig({ ...config, messaging_provider: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="simulator">Built-in WhatsApp Simulator (Recommended for Demo)</option>
              <option value="twilio">Twilio WhatsApp Sandbox</option>
              <option value="meta">Meta WhatsApp Cloud API</option>
            </select>
          </div>

          <div>
            <label htmlFor="cfg-group-phones" className="mb-1 block text-xs font-medium text-slate-700">
              Auto-Notify WhatsApp Group Numbers (sent automatically on every price update)
            </label>
            <input
              id="cfg-group-phones"
              type="text"
              placeholder="+917017336936, +919302284380"
              value={config.whatsapp_alert_recipients || ''}
              onChange={(e) => setConfig({ ...config, whatsapp_alert_recipients: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-mono"
            />
            <p className="mt-1 text-[11px] text-slate-500">
              Comma-separated phone numbers. Every manual price update or simulator run automatically sends a WhatsApp notification to these numbers.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <input
              id="cfg-only-group"
              type="checkbox"
              checked={Boolean(config.twilio_only_broadcast_group)}
              onChange={(e) => setConfig({ ...config, twilio_only_broadcast_group: e.target.checked })}
              className="h-4 w-4 accent-emerald-700"
            />
            <label htmlFor="cfg-only-group" className="text-xs text-slate-700">
              In Twilio mode, send real WhatsApp API calls only to the group numbers above (keeps seeded demo retailers in Simulator to save Twilio Sandbox quota)
            </label>
          </div>

          <div className="space-y-2 rounded-xl bg-slate-50 p-4 text-xs">
            <div className="flex items-center gap-1.5 font-semibold text-slate-700">
              <ShieldCheck className="h-4 w-4 text-emerald-700" /> Provider Readiness (Secrets stay server-side)
            </div>
            {Object.entries(config.provider_status || {}).map(([name, info]) => (
              <div key={name} className="flex items-center justify-between border-t border-slate-200 pt-2">
                <div>
                  <span className="font-semibold uppercase text-slate-800">{name}</span>
                  <div className="text-slate-500">{info.description}</div>
                </div>
                <span
                  className={`shrink-0 rounded-full px-2.5 py-0.5 font-semibold ${
                    info.configured ? 'bg-emerald-100 text-emerald-800' : 'bg-amber-100 text-amber-800'
                  }`}
                >
                  {info.configured ? 'Ready' : 'Fallback to Simulator'}
                </span>
              </div>
            ))}
          </div>

          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
          >
            <Save className="h-4 w-4" /> {saving ? 'Saving...' : 'Save Configuration'}
          </button>
        </div>
      </form>

      {/* Agent Assignment Status */}
      <div className="rounded-xl border border-emerald-900/10 bg-white p-6 shadow-sm">
        <h2 className="mb-3 text-base font-semibold text-slate-900">Sales Agent Availability & Workload</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <th className="py-2">Agent</th>
                <th className="py-2">Email</th>
                <th className="py-2">Assigned Clusters</th>
                <th className="py-2">Open Chats</th>
                <th className="py-2">Status</th>
                <th className="py-2 text-right">Toggle</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {agents
                .filter((a) => a.role === 'agent')
                .map((ag) => (
                  <tr key={ag.id}>
                    <td className="py-2.5 font-semibold text-slate-900">{ag.name}</td>
                    <td className="py-2.5 text-xs text-slate-600">{ag.email}</td>
                    <td className="py-2.5 tabular-nums">{ag.assigned_clusters_count}</td>
                    <td className="py-2.5 tabular-nums">{ag.open_conversations}</td>
                    <td className="py-2.5">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          ag.active ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-700'
                        }`}
                      >
                        {ag.active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => toggleAgentActive(ag)}
                        className="rounded-lg border border-slate-300 px-3 py-1 text-xs font-medium hover:bg-slate-50"
                      >
                        {ag.active ? 'Set Inactive' : 'Set Active'}
                      </button>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
