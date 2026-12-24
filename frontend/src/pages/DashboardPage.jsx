import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Bell,
  GitBranch,
  Headphones,
  MapPin,
  Package,
  Play,
  RefreshCw,
  TrendingUp,
  UserCheck,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import api from '../api/client';
import { useWebSocket } from '../context/WebSocketContext';

const DISTRICT_COLORS = {
  Lucknow: '#0f766e',
  Barabanki: '#16a34a',
  Sitapur: '#ca8a04',
  Kanpur: '#2563eb',
};

export default function DashboardPage() {
  const { subscribe } = useWebSocket();
  const [stats, setStats] = useState(null);
  const [trends, setTrends] = useState(null);
  const [dist, setDist] = useState(null);
  const [activity, setActivity] = useState(null);
  const [products, setProducts] = useState([]);
  const [selectedSkuId, setSelectedSkuId] = useState('');
  const [loading, setLoading] = useState(true);
  const [runningSim, setRunningSim] = useState(false);
  const [banner, setBanner] = useState('');

  const fetchAll = useCallback(async (skuOverride = selectedSkuId) => {
    try {
      const [sRes, tRes, dRes, aRes, pRes] = await Promise.all([
        api.get('/api/dashboard/stats'),
        api.get('/api/dashboard/price-trends', { params: skuOverride ? { sku_id: skuOverride } : {} }),
        api.get('/api/dashboard/cluster-distribution'),
        api.get('/api/dashboard/recent-activity'),
        api.get('/api/products', { params: { page_size: 50 } }),
      ]);
      setStats(sRes.data);
      setTrends(tRes.data);
      setDist(dRes.data);
      setActivity(aRes.data);
      setProducts(pRes.data.items || []);
      if (!skuOverride && tRes.data?.sku_id) {
        setSelectedSkuId(String(tRes.data.sku_id));
      }
    } finally {
      setLoading(false);
    }
  }, [selectedSkuId]);

  useEffect(() => {
    fetchAll();
  }, [fetchAll]);

  useEffect(() => {
    return subscribe((msg) => {
      if (['price_update_completed', 'cluster_recalculated', 'new_price_alert', 'new_agent_conversation'].includes(msg.event)) {
        fetchAll();
      }
    });
  }, [subscribe, fetchAll]);

  const handleRunSimulator = async () => {
    setRunningSim(true);
    setBanner('');
    try {
      const res = await api.post('/api/prices/run', { variation_percent: 4.5, trigger_alerts: true });
      const d = res.data;
      setBanner(
        `Run #${d.run_id} completed: ${d.rows_changed} price changes, ${d.clusters_active} active clusters, ${d.changes_logged} cluster log events, ${d.alerts?.sent || 0} retailer alerts sent.`
      );
      await fetchAll();
    } catch (err) {
      setBanner(err.response?.data?.detail || 'Simulator run failed.');
    } finally {
      setRunningSim(false);
    }
  };

  if (loading) {
    return (
      <div className="flex h-64 items-center justify-center text-sm text-slate-500">
        Loading Gramik Price Intelligence overview...
      </div>
    );
  }

  const statCards = [
    { label: 'Total Products', value: stats?.total_products ?? 0, icon: Package, tone: 'bg-emerald-50 text-emerald-700' },
    { label: 'Total Retailers', value: stats?.total_retailers ?? 0, icon: Users, tone: 'bg-teal-50 text-teal-700' },
    { label: 'UP Districts', value: stats?.total_districts ?? 0, icon: MapPin, tone: 'bg-lime-50 text-lime-700' },
    { label: 'Sales Agents', value: stats?.total_agents ?? 0, icon: UserCheck, tone: 'bg-green-50 text-green-700' },
    { label: 'Active Clusters', value: stats?.current_price_clusters ?? 0, icon: GitBranch, tone: 'bg-emerald-50 text-emerald-800' },
    { label: 'Price Runs', value: stats?.total_price_updates ?? 0, icon: RefreshCw, tone: 'bg-sky-50 text-sky-700' },
    { label: 'Price Changes', value: stats?.price_changes_detected ?? 0, icon: TrendingUp, tone: 'bg-amber-50 text-amber-700' },
    { label: 'Pending Agent Chats', value: stats?.pending_agent_conversations ?? 0, icon: Headphones, tone: 'bg-rose-50 text-rose-700' },
  ];

  const districtsPresent = Object.keys(DISTRICT_COLORS).filter((d) =>
    (trends?.price_movement_24h || []).some((pt) => pt[d] !== undefined)
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Price Intelligence Overview</h1>
          <p className="text-sm text-slate-500">
            Real-time K-Means price clustering, anomaly alerts, and UP retailer engagement
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <label htmlFor="dash-sku-select" className="text-xs font-medium text-slate-600">
              Chart SKU:
            </label>
            <select
              id="dash-sku-select"
              value={selectedSkuId}
              onChange={(e) => {
                setSelectedSkuId(e.target.value);
                fetchAll(e.target.value);
              }}
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-emerald-600 focus:outline-none"
            >
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            onClick={handleRunSimulator}
            disabled={runningSim}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:opacity-60"
          >
            <Play className="h-4 w-4" />
            {runningSim ? 'Running Pipeline...' : 'Run Price Simulator'}
          </button>
        </div>
      </div>

      {banner && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-900">
          {banner}
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        {statCards.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className="rounded-xl border border-emerald-900/10 bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-500">{label}</span>
              <span className={`rounded-lg p-2 ${tone}`}>
                <Icon className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-2 text-2xl font-bold tabular-nums text-slate-900">{value}</div>
          </div>
        ))}
      </div>

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div className="rounded-xl border border-emerald-900/10 bg-white p-5 shadow-sm">
          <h2 className="mb-1 text-base font-semibold text-slate-900">24-Hour Price Movement by District</h2>
          <p className="mb-4 text-xs text-slate-500">Hourly average SKU price across UP dark stores (INR)</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trends?.price_movement_24h || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="time" tick={{ fontSize: 11 }} />
                <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                {districtsPresent.map((d) => (
                  <Line
                    key={d}
                    type="monotone"
                    dataKey={d}
                    stroke={DISTRICT_COLORS[d]}
                    strokeWidth={2}
                    dot={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-emerald-900/10 bg-white p-5 shadow-sm">
          <h2 className="mb-1 text-base font-semibold text-slate-900">District-Wise Price Comparison</h2>
          <p className="mb-4 text-xs text-slate-500">Current Min / Avg / Max price spread across districts</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={trends?.district_comparison || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="district" tick={{ fontSize: 12 }} />
                <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="min_price" name="Min (Rs.)" fill="#86efac" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avg_price" name="Avg (Rs.)" fill="#15803d" radius={[4, 4, 0, 0]} />
                <Bar dataKey="max_price" name="Max (Rs.)" fill="#0f3d2e" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Charts Row 2 */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div className="rounded-xl border border-emerald-900/10 bg-white p-5 shadow-sm">
          <h2 className="mb-1 text-base font-semibold text-slate-900">Cluster Membership Size</h2>
          <p className="mb-4 text-xs text-slate-500">Number of dark-store locations grouped per active price cluster</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={dist?.by_cluster || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-20} textAnchor="end" height={55} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="members" name="Dark Stores" fill="#16a34a" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-emerald-900/10 bg-white p-5 shadow-sm">
          <h2 className="mb-1 text-base font-semibold text-slate-900">Price Changes Over Time</h2>
          <p className="mb-4 text-xs text-slate-500">SKU-location rows modified per price ingestion run</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={trends?.price_changes_over_time || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="run_id" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="rows_changed" name="Rows Changed" fill="#0d9488" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent SKU-Location Price Changes Table */}
      <div className="rounded-xl border border-emerald-900/10 bg-white p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Recent SKU Price Changes</h2>
            <p className="text-xs text-slate-500">
              Latest price movements detected across UP dark stores (existing locked deals remain unaffected)
            </p>
          </div>
          <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800">
            {(activity?.recent_price_changes || []).length} latest shifts
          </span>
        </div>

        <div tabIndex={0} role="region" aria-label="Recent SKU price changes" className="table-wrapper max-h-72">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 font-semibold uppercase tracking-wider text-slate-600">
                <th className="px-3 py-2.5">Product / SKU</th>
                <th className="px-3 py-2.5">District & Store</th>
                <th className="px-3 py-2.5">Previous Price</th>
                <th className="px-3 py-2.5">New Price</th>
                <th className="px-3 py-2.5">% Change</th>
                <th className="px-3 py-2.5">Run</th>
                <th className="px-3 py-2.5">Recorded</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(activity?.recent_price_changes || []).length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-3 py-6 text-center text-slate-500">
                    No price changes recorded yet.
                  </td>
                </tr>
              ) : (
                (activity?.recent_price_changes || []).map((pc) => {
                  const pct = pc.pct_change;
                  const tone =
                    pct > 0 ? 'bg-rose-50 text-rose-700' : pct < 0 ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600';
                  return (
                    <tr key={pc.id} className="hover:bg-emerald-50/30">
                      <td className="px-3 py-2.5">
                        <div className="font-semibold text-slate-900">{pc.product_name}</div>
                        <div className="text-[11px] text-slate-500">
                          {pc.sku_code} • {pc.category}
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="font-medium text-slate-800">{pc.district}</div>
                        <div className="text-[11px] text-slate-500">{pc.dark_store}</div>
                      </td>
                      <td className="px-3 py-2.5 tabular-nums text-slate-500">
                        Rs. {pc.previous_price.toFixed(2)}
                      </td>
                      <td className="px-3 py-2.5 font-bold tabular-nums text-slate-900">
                        Rs. {pc.new_price.toFixed(2)}
                      </td>
                      <td className="px-3 py-2.5">
                        <span className={`inline-block rounded-full px-2 py-0.5 font-semibold tabular-nums ${tone}`}>
                          {pct > 0 ? `+${pct}%` : `${pct}%`}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 font-semibold text-slate-700">#{pc.run_id}</td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-slate-500">
                        {new Date(pc.recorded_at).toLocaleString()}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Activity Feed Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-emerald-900/10 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <Activity className="h-4 w-4 text-emerald-700" />
            <h2 className="text-sm font-semibold text-slate-900">Recent Price Runs</h2>
          </div>
          <div className="space-y-2.5">
            {(activity?.recent_price_updates || []).map((r) => (
              <div key={r.id} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2 text-xs">
                <div>
                  <div className="font-semibold text-slate-800">Run #{r.id}</div>
                  <div className="text-slate-500">{new Date(r.started_at).toLocaleString()}</div>
                </div>
                <div className="text-right">
                  <div className="font-semibold tabular-nums text-emerald-700">{r.rows_changed} changed</div>
                  <div className="text-slate-500">{r.rows_in} rows</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-emerald-900/10 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <GitBranch className="h-4 w-4 text-emerald-700" />
            <h2 className="text-sm font-semibold text-slate-900">Recent Cluster Changes</h2>
          </div>
          <div className="space-y-2.5">
            {(activity?.recent_cluster_changes || []).slice(0, 6).map((ch) => (
              <div key={ch.id} className="rounded-lg bg-slate-50 px-3 py-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-800">{ch.sku_name || `Cluster #${ch.cluster_id}`}</span>
                  <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800">
                    {ch.change_type}
                  </span>
                </div>
                <p className="mt-1 line-clamp-1 text-slate-500">{ch.details}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-emerald-900/10 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center gap-2">
            <Bell className="h-4 w-4 text-emerald-700" />
            <h2 className="text-sm font-semibold text-slate-900">Recent Alerts Sent</h2>
          </div>
          <div className="space-y-2.5">
            {(activity?.recent_alerts || []).slice(0, 6).map((al) => (
              <div key={al.id} className="rounded-lg bg-slate-50 px-3 py-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-800">{al.shop_name}</span>
                  <span className="rounded bg-teal-100 px-1.5 py-0.5 text-[10px] font-semibold text-teal-800">
                    {al.status}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-slate-500">{al.message}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
