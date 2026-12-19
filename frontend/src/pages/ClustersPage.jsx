import { useCallback, useEffect, useState } from 'react';
import { GitBranch, RefreshCw, Search, UserCheck } from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import api from '../api/client';
import ModalDialog from '../components/ModalDialog';
import { useWebSocket } from '../context/WebSocketContext';

export default function ClustersPage() {
  const { subscribe } = useWebSocket();
  const [clusters, setClusters] = useState([]);
  const [search, setSearch] = useState('');
  const [selectedCluster, setSelectedCluster] = useState(null);
  const [clusterTrends, setClusterTrends] = useState([]);
  const [recalculating, setRecalculating] = useState(false);

  const fetchClusters = useCallback(async () => {
    const res = await api.get('/api/clusters');
    setClusters(res.data || []);
  }, []);

  useEffect(() => {
    fetchClusters();
  }, [fetchClusters]);

  useEffect(() => {
    return subscribe((msg) => {
      if (msg.event === 'cluster_recalculated' || msg.event === 'price_update_completed') {
        fetchClusters();
      }
    });
  }, [subscribe, fetchClusters]);

  const openDetail = async (cl) => {
    const [dRes, tRes] = await Promise.all([
      api.get(`/api/clusters/${cl.id}`),
      api.get(`/api/clusters/${cl.id}/trends`),
    ]);
    setSelectedCluster(dRes.data);
    setClusterTrends(tRes.data || []);
  };

  const handleRecalculate = async () => {
    setRecalculating(true);
    try {
      await api.post('/api/clusters/recalculate');
      await fetchClusters();
    } finally {
      setRecalculating(false);
    }
  };

  const filtered = clusters.filter((c) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      c.label.toLowerCase().includes(q) ||
      c.product_name.toLowerCase().includes(q) ||
      (c.agent_name || '').toLowerCase().includes(q) ||
      c.districts.join(' ').toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">ML Price Clusters</h1>
          <p className="text-sm text-slate-500">
            Comparable SKU-location price groups discovered via Scikit-learn K-Means
          </p>
        </div>
        <button
          type="button"
          onClick={handleRecalculate}
          disabled={recalculating}
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-60"
        >
          <RefreshCw className={`h-4 w-4 ${recalculating ? 'animate-spin' : ''}`} />
          {recalculating ? 'Recalculating...' : 'Recalculate Clusters'}
        </button>
      </div>

      <search className="block rounded-xl border border-emerald-900/10 bg-white p-4 shadow-sm">
        <div className="relative max-w-md">
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
          <input
            type="search"
            aria-label="Search clusters"
            placeholder="Filter by product, district, label, or agent..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-emerald-600 focus:outline-none"
          />
        </div>
      </search>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {filtered.map((cl) => (
          <div
            key={cl.id}
            className="flex flex-col justify-between rounded-xl border border-emerald-900/10 bg-white p-5 shadow-sm transition hover:border-emerald-400"
          >
            <div>
              <div className="flex items-start justify-between gap-2">
                <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-100 px-2.5 py-1 text-xs font-semibold text-emerald-800">
                  <GitBranch className="h-3.5 w-3.5" /> Cluster #{cl.id}
                </span>
                <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                  {cl.method}
                </span>
              </div>

              <h2 className="mt-3 text-sm font-bold text-slate-900">{cl.label}</h2>
              <p className="mt-1 text-xs text-slate-500">
                {cl.sku_code} • {cl.category}
              </p>

              <div className="mt-4 grid grid-cols-3 gap-2 rounded-xl bg-slate-50 p-3 text-center">
                <div>
                  <div className="text-[11px] text-slate-500">Min</div>
                  <div className="text-sm font-bold tabular-nums text-slate-900">Rs. {cl.min_price}</div>
                </div>
                <div>
                  <div className="text-[11px] text-slate-500">Avg</div>
                  <div className="text-sm font-bold tabular-nums text-emerald-700">Rs. {cl.avg_price}</div>
                </div>
                <div>
                  <div className="text-[11px] text-slate-500">Max</div>
                  <div className="text-sm font-bold tabular-nums text-slate-900">Rs. {cl.max_price}</div>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {cl.districts.map((d) => (
                  <span key={d} className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-800">
                    {d}
                  </span>
                ))}
              </div>
            </div>

            <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs text-slate-600">
              <div className="space-y-0.5">
                <div className="flex items-center gap-1 font-medium text-slate-700">
                  <UserCheck className="h-3.5 w-3.5 text-emerald-700" />
                  <span>{cl.agent_name || 'Unassigned'}</span>
                </div>
                <div>
                  {cl.member_count} dark stores • {cl.retailer_count} retailers
                </div>
              </div>
              <button
                type="button"
                onClick={() => openDetail(cl)}
                className="rounded-lg bg-emerald-50 px-3 py-1.5 font-semibold text-emerald-800 hover:bg-emerald-100"
              >
                View Details
              </button>
            </div>
          </div>
        ))}
      </div>

      <ModalDialog
        open={Boolean(selectedCluster)}
        onClose={() => setSelectedCluster(null)}
        title={selectedCluster ? `Cluster #${selectedCluster.id}: ${selectedCluster.label}` : ''}
        maxWidth="max-w-3xl"
      >
        {selectedCluster && (
          <div className="space-y-5">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl bg-slate-50 p-3">
                <div className="text-xs text-slate-500">Method</div>
                <div className="text-sm font-semibold text-slate-900">{selectedCluster.method}</div>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <div className="text-xs text-slate-500">Silhouette Score</div>
                <div className="text-sm font-semibold tabular-nums text-slate-900">
                  {selectedCluster.silhouette_score ?? 'N/A (small)'}
                </div>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <div className="text-xs text-slate-500">Assigned Agent</div>
                <div className="text-sm font-semibold text-emerald-800">
                  {selectedCluster.agent?.name || 'Unassigned'}
                </div>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <div className="text-xs text-slate-500">Retailers Linked</div>
                <div className="text-sm font-semibold text-slate-900">
                  {selectedCluster.retailers?.length || 0}
                </div>
              </div>
            </div>

            <div>
              <h3 className="mb-2 text-sm font-semibold text-slate-900">Cluster Price Trend</h3>
              <div className="h-48 rounded-xl border border-slate-200 p-2">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={clusterTrends}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="time" tick={{ fontSize: 11 }} />
                    <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="avg_price" name="Avg Price" stroke="#15803d" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div>
              <h3 className="mb-2 text-sm font-semibold text-slate-900">Cluster Members (Dark Stores)</h3>
              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-600">
                    <tr>
                      <th className="px-3 py-2">District</th>
                      <th className="px-3 py-2">Dark Store</th>
                      <th className="px-3 py-2">PIN</th>
                      <th className="px-3 py-2">Current Price</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {selectedCluster.members?.map((m) => (
                      <tr key={m.location_id}>
                        <td className="px-3 py-2 font-medium">{m.district}</td>
                        <td className="px-3 py-2">{m.dark_store_name}</td>
                        <td className="px-3 py-2">{m.pin_code}</td>
                        <td className="px-3 py-2 font-semibold tabular-nums">Rs. {m.current_price}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <h3 className="mb-2 text-sm font-semibold text-slate-900">Associated Retailers</h3>
                <div className="max-h-40 space-y-1.5 overflow-y-auto rounded-xl border border-slate-200 p-2.5 text-xs">
                  {selectedCluster.retailers?.map((r) => (
                    <div key={r.id} className="flex justify-between rounded bg-slate-50 px-2.5 py-1.5">
                      <span className="font-medium text-slate-800">{r.shop_name}</span>
                      <span className="text-slate-500">{r.district}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h3 className="mb-2 text-sm font-semibold text-slate-900">Recent Cluster Changes</h3>
                <div className="max-h-40 space-y-1.5 overflow-y-auto rounded-xl border border-slate-200 p-2.5 text-xs">
                  {selectedCluster.recent_changes?.length === 0 ? (
                    <p className="text-slate-400">No historical changes recorded.</p>
                  ) : (
                    selectedCluster.recent_changes?.map((ch) => (
                      <div key={ch.id} className="rounded bg-slate-50 px-2.5 py-1.5">
                        <div className="font-semibold text-emerald-800">
                          {ch.change_type} (Run #{ch.run_id})
                        </div>
                        <div className="text-slate-600">{ch.details}</div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </div>
        )}
      </ModalDialog>
    </div>
  );
}
