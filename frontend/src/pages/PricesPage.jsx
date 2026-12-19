import { useCallback, useEffect, useState } from 'react';
import { ArrowUpDown, Edit3, Play, Search, Square } from 'lucide-react';
import api from '../api/client';
import ModalDialog from '../components/ModalDialog';
import { useWebSocket } from '../context/WebSocketContext';

export default function PricesPage() {
  const { subscribe } = useWebSocket();
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [district, setDistrict] = useState('');
  const [category, setCategory] = useState('');
  const [sortBy, setSortBy] = useState('updated_at');
  const [sortDir, setSortDir] = useState('desc');
  const [simStatus, setSimStatus] = useState({ running: false, next_run_at: null });
  const [runningSim, setRunningSim] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [editItem, setEditItem] = useState(null);
  const [newPrice, setNewPrice] = useState('');
  const [savingPrice, setSavingPrice] = useState(false);

  const pageSize = 20;

  const fetchPrices = useCallback(async () => {
    const [pRes, sRes] = await Promise.all([
      api.get('/api/prices', {
        params: {
          search: search || undefined,
          district: district || undefined,
          category: category || undefined,
          sort_by: sortBy,
          sort_dir: sortDir,
          page,
          page_size: pageSize,
        },
      }),
      api.get('/api/prices/simulator/status'),
    ]);
    setItems(pRes.data.items || []);
    setTotal(pRes.data.total || 0);
    setSimStatus(sRes.data);
  }, [search, district, category, sortBy, sortDir, page]);

  useEffect(() => {
    fetchPrices();
  }, [fetchPrices]);

  useEffect(() => {
    return subscribe((msg) => {
      if (msg.event === 'price_update_completed' || msg.event === 'cluster_recalculated') {
        fetchPrices();
      }
    });
  }, [subscribe, fetchPrices]);

  const toggleSort = (col) => {
    if (sortBy === col) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortBy(col);
      setSortDir('asc');
    }
    setPage(1);
  };

  const handleTriggerRun = async () => {
    setRunningSim(true);
    setStatusMsg('');
    try {
      const res = await api.post('/api/prices/run', { variation_percent: 4.5, trigger_alerts: true });
      const d = res.data;
      const g = d.group_alerts;
      const groupNote = g?.recipients
        ? ` WhatsApp group (${g.recipients} numbers): ${g.sent} sent${g.failed ? `, ${g.failed} failed` : ''}${g.error ? ` (${g.error})` : ''}.`
        : '';
      setStatusMsg(
        `Price run #${d.run_id} finished: ${d.rows_changed} updated, ${d.changes_logged} cluster log events, ${d.alerts?.sent || 0} cluster alerts.${groupNote}`
      );
      await fetchPrices();
    } catch (err) {
      setStatusMsg(err.response?.data?.detail || 'Failed to trigger price run.');
    } finally {
      setRunningSim(false);
    }
  };

  const handleToggleAutoSim = async () => {
    const endpoint = simStatus.running ? '/api/prices/simulator/stop' : '/api/prices/simulator/start';
    const res = await api.post(endpoint);
    setSimStatus(res.data);
  };

  const handleSaveManualPrice = async (e) => {
    e.preventDefault();
    if (!editItem) return;
    setSavingPrice(true);
    try {
      const res = await api.post('/api/prices/update', {
        sku_id: editItem.sku_id,
        location_id: editItem.location_id,
        new_price: Number(newPrice),
        trigger_alerts: true,
      });
      const g = res.data.group_alerts;
      const groupNote = g?.recipients
        ? ` Group WhatsApp (${g.recipients}): ${g.sent} sent${g.failed ? `, ${g.failed} failed` : ''}${g.error ? ` (${g.error})` : ''}.`
        : '';
      setStatusMsg(
        `Updated ${editItem.product_name} (${editItem.dark_store}) to Rs. ${newPrice}. Cluster alerts: ${res.data.alerts?.sent || 0}.${groupNote}`
      );
      setEditItem(null);
      await fetchPrices();
    } catch (err) {
      setStatusMsg(err.response?.data?.detail || 'Price update failed.');
    } finally {
      setSavingPrice(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Live Price Management</h1>
          <p className="text-sm text-slate-500">
            SKU-location dark store prices with automated K-Means cluster assignment
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleToggleAutoSim}
            className={`inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-sm font-semibold transition ${
              simStatus.running
                ? 'border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100'
                : 'border-emerald-300 bg-white text-emerald-800 hover:bg-emerald-50'
            }`}
          >
            {simStatus.running ? <Square className="h-4 w-4" /> : <Play className="h-4 w-4" />}
            {simStatus.running ? 'Stop Auto Simulator' : 'Start Auto Simulator'}
          </button>

          <button
            type="button"
            onClick={handleTriggerRun}
            disabled={runningSim}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-60"
          >
            <Play className="h-4 w-4" />
            {runningSim ? 'Running...' : 'Run Price Simulator'}
          </button>
        </div>
      </div>

      {statusMsg && (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-900">
          {statusMsg}
        </div>
      )}

      {/* Search and Filters */}
      <search className="rounded-xl border border-emerald-900/10 bg-white p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <div className="relative sm:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <input
              type="search"
              aria-label="Search SKU, product, brand, or dark store"
              placeholder="Search SKU, product, brand, or dark store..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              className="w-full rounded-xl border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter by district"
            value={district}
            onChange={(e) => {
              setDistrict(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
          >
            <option value="">All Districts</option>
            <option value="Lucknow">Lucknow</option>
            <option value="Barabanki">Barabanki</option>
            <option value="Sitapur">Sitapur</option>
            <option value="Kanpur">Kanpur</option>
          </select>

          <select
            aria-label="Filter by category"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
          >
            <option value="">All Categories</option>
            <option value="Fertilisers">Fertilisers</option>
            <option value="Seeds">Seeds</option>
            <option value="Crop Protection">Crop Protection</option>
            <option value="Crop Nutrition">Crop Nutrition</option>
          </select>
        </div>
      </search>

      {/* Table */}
      <div className="rounded-xl border border-emerald-900/10 bg-white shadow-sm">
        <div tabIndex={0} role="region" aria-label="Live prices table" className="table-wrapper max-h-[65vh]">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-600">
                <th className="px-4 py-3">
                  <button type="button" onClick={() => toggleSort('product_name')} className="inline-flex items-center gap-1 hover:text-emerald-800">
                    Product / SKU <ArrowUpDown className="h-3.5 w-3.5" />
                  </button>
                </th>
                <th className="px-4 py-3">Brand & Pack</th>
                <th className="px-4 py-3">
                  <button type="button" onClick={() => toggleSort('district')} className="inline-flex items-center gap-1 hover:text-emerald-800">
                    District / Store <ArrowUpDown className="h-3.5 w-3.5" />
                  </button>
                </th>
                <th className="px-4 py-3">
                  <button type="button" onClick={() => toggleSort('price')} className="inline-flex items-center gap-1 hover:text-emerald-800">
                    Current Price <ArrowUpDown className="h-3.5 w-3.5" />
                  </button>
                </th>
                <th className="px-4 py-3">Previous</th>
                <th className="px-4 py-3">
                  <button type="button" onClick={() => toggleSort('pct_change')} className="inline-flex items-center gap-1 hover:text-emerald-800">
                    % Change <ArrowUpDown className="h-3.5 w-3.5" />
                  </button>
                </th>
                <th className="px-4 py-3">Cluster</th>
                <th className="px-4 py-3">Updated</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-4 py-10 text-center text-slate-500">
                    No price entries matched your filters.
                  </td>
                </tr>
              ) : (
                items.map((row) => {
                  const pct = row.pct_change;
                  const pctTone =
                    pct > 0 ? 'bg-rose-50 text-rose-700' : pct < 0 ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600';
                  return (
                    <tr key={row.id} className="hover:bg-emerald-50/30">
                      <td className="px-4 py-3">
                        <div className="font-semibold text-slate-900">{row.product_name}</div>
                        <div className="text-xs text-slate-500">
                          {row.sku_code} • {row.category}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-700">
                        <div>{row.brand}</div>
                        <div className="text-xs text-slate-500">{row.pack_size}</div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-800">{row.district}</div>
                        <div className="text-xs text-slate-500">{row.dark_store}</div>
                      </td>
                      <td className="px-4 py-3 font-bold tabular-nums text-slate-900">
                        Rs. {row.current_price.toFixed(2)}
                      </td>
                      <td className="px-4 py-3 tabular-nums text-slate-500">
                        Rs. {row.previous_price.toFixed(2)}
                      </td>
                      <td className="px-4 py-3">
                        <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ${pctTone}`}>
                          {pct > 0 ? `+${pct}%` : `${pct}%`}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        {row.cluster_id ? (
                          <span className="inline-block rounded-lg bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-800">
                            #{row.cluster_id}
                          </span>
                        ) : (
                          <span className="text-xs text-slate-400">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500">
                        {new Date(row.updated_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => {
                            setEditItem(row);
                            setNewPrice(String(row.current_price));
                          }}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-emerald-500 hover:text-emerald-800"
                        >
                          <Edit3 className="h-3.5 w-3.5" /> Update
                        </button>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
          <span>
            Showing {(page - 1) * pageSize + 1}–{Math.min(page * pageSize, total)} of {total} SKU-location prices
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="rounded-lg border border-slate-300 px-3 py-1 font-medium disabled:opacity-40"
            >
              Previous
            </button>
            <span>
              Page {page} of {totalPages}
            </span>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-lg border border-slate-300 px-3 py-1 font-medium disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>

      {/* Manual Price Update Modal */}
      <ModalDialog
        open={Boolean(editItem)}
        onClose={() => setEditItem(null)}
        title={`Update Price — ${editItem?.product_name || ''}`}
        maxWidth="max-w-md"
      >
        {editItem && (
          <form onSubmit={handleSaveManualPrice} className="space-y-4">
            <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
              <div>
                <strong>Location:</strong> {editItem.district} — {editItem.dark_store}
              </div>
              <div className="mt-1">
                <strong>Current Price:</strong> Rs. {editItem.current_price.toFixed(2)}
              </div>
            </div>

            <div>
              <label htmlFor="manual-price-input" className="mb-1.5 block text-sm font-medium text-slate-700">
                New Price (Rs.)
              </label>
              <input
                id="manual-price-input"
                type="number"
                step="0.01"
                min="1"
                required
                autoFocus
                value={newPrice}
                onChange={(e) => setNewPrice(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
              />
              <p className="mt-1 text-xs text-slate-500">
                Saving triggers K-Means recalculation and threshold alerts automatically.
              </p>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEditItem(null)}
                className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={savingPrice}
                className="rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
              >
                {savingPrice ? 'Updating...' : 'Save & Recalculate'}
              </button>
            </div>
          </form>
        )}
      </ModalDialog>
    </div>
  );
}
