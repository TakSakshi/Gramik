import { useCallback, useEffect, useState } from 'react';
import { History } from 'lucide-react';
import api from '../api/client';
import { useWebSocket } from '../context/WebSocketContext';

const BADGE_MAP = {
  CREATED: 'bg-emerald-100 text-emerald-800',
  REMOVED: 'bg-rose-100 text-rose-800',
  RANGE_CHANGED: 'bg-amber-100 text-amber-800',
  MEMBER_MOVED: 'bg-sky-100 text-sky-800',
};

export default function ClusterChangesPage() {
  const { subscribe } = useWebSocket();
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [changeType, setChangeType] = useState('');
  const [runId, setRunId] = useState('');
  const pageSize = 25;

  const fetchLogs = useCallback(async () => {
    const res = await api.get('/api/cluster-changes', {
      params: {
        change_type: changeType || undefined,
        run_id: runId ? Number(runId) : undefined,
        page,
        page_size: pageSize,
      },
    });
    setItems(res.data.items || []);
    setTotal(res.data.total || 0);
  }, [changeType, runId, page]);

  useEffect(() => {
    fetchLogs();
  }, [fetchLogs]);

  useEffect(() => {
    return subscribe((msg) => {
      if (msg.event === 'cluster_recalculated' || msg.event === 'price_update_completed') {
        fetchLogs();
      }
    });
  }, [subscribe, fetchLogs]);

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Cluster Change Log</h1>
          <p className="text-sm text-slate-500">
            Audit trail of cluster creations, removals, price range shifts, and dark-store movements
          </p>
        </div>
        <div className="inline-flex items-center gap-2 rounded-xl bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-800">
          <History className="h-4 w-4" /> {total} audit events recorded
        </div>
      </div>

      <search className="block rounded-xl border border-emerald-900/10 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap gap-3">
          <select
            aria-label="Filter by change type"
            value={changeType}
            onChange={(e) => {
              setChangeType(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
          >
            <option value="">All Change Types</option>
            <option value="CREATED">CREATED</option>
            <option value="RANGE_CHANGED">RANGE_CHANGED</option>
            <option value="MEMBER_MOVED">MEMBER_MOVED</option>
            <option value="REMOVED">REMOVED</option>
          </select>

          <input
            type="number"
            aria-label="Filter by price run ID"
            placeholder="Filter by Price Run ID..."
            value={runId}
            onChange={(e) => {
              setRunId(e.target.value);
              setPage(1);
            }}
            className="w-52 rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
          />
        </div>
      </search>

      <div className="rounded-xl border border-emerald-900/10 bg-white shadow-sm">
        <div tabIndex={0} role="region" aria-label="Cluster change log table" className="table-wrapper max-h-[65vh]">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-600">
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">Run ID</th>
                <th className="px-4 py-3">Change Type</th>
                <th className="px-4 py-3">SKU</th>
                <th className="px-4 py-3">Location</th>
                <th className="px-4 py-3">Previous Cluster / Value</th>
                <th className="px-4 py-3">New Cluster / Value</th>
                <th className="px-4 py-3">Price Shift</th>
                <th className="px-4 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-10 text-center text-sm text-slate-500">
                    No cluster change events found.
                  </td>
                </tr>
              ) : (
                items.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50/80">
                    <td className="whitespace-nowrap px-4 py-3 text-slate-500">
                      {new Date(row.timestamp).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 font-semibold tabular-nums text-slate-700">
                      #{row.price_run_id}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          BADGE_MAP[row.change_type] || 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {row.change_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-900">{row.sku || '—'}</td>
                    <td className="px-4 py-3 text-slate-600">{row.location || '—'}</td>
                    <td className="max-w-[180px] truncate px-4 py-3 text-slate-600" title={row.previous_cluster || ''}>
                      {row.previous_cluster || '—'}
                    </td>
                    <td className="max-w-[180px] truncate px-4 py-3 font-medium text-slate-800" title={row.new_cluster || ''}>
                      {row.new_cluster || '—'}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 tabular-nums text-slate-700">
                      {row.previous_price != null && row.new_price != null
                        ? `Rs. ${row.previous_price} -> Rs. ${row.new_price}`
                        : '—'}
                    </td>
                    <td className="max-w-xs px-4 py-3 text-slate-600">{row.details}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
          <span>
            Page {page} of {totalPages} ({total} total)
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="rounded-lg border border-slate-300 px-3 py-1 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-lg border border-slate-300 px-3 py-1 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
