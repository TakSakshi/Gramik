import { useCallback, useEffect, useState } from 'react';
import { Edit2, Eye, Plus, Search } from 'lucide-react';
import api from '../api/client';
import ModalDialog from '../components/ModalDialog';

const EMPTY_FORM = {
  phone: '+91',
  shop_name: '',
  owner_name: '',
  pin_code: '',
  district: 'Lucknow',
  language: 'hi',
};

export default function RetailersPage() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [district, setDistrict] = useState('');
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [formData, setFormData] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState('');
  const [profile, setProfile] = useState(null);
  const pageSize = 20;

  const fetchRetailers = useCallback(async () => {
    const res = await api.get('/api/retailers', {
      params: {
        search: search || undefined,
        district: district || undefined,
        page,
        page_size: pageSize,
      },
    });
    setItems(res.data.items || []);
    setTotal(res.data.total || 0);
  }, [search, district, page]);

  useEffect(() => {
    fetchRetailers();
  }, [fetchRetailers]);

  const openAdd = () => {
    setEditingId(null);
    setFormData(EMPTY_FORM);
    setFormError('');
    setFormOpen(true);
  };

  const openEdit = (r) => {
    setEditingId(r.id);
    setFormData({
      phone: r.phone,
      shop_name: r.shop_name,
      owner_name: r.owner_name,
      pin_code: r.pin_code,
      district: r.district,
      language: r.language,
    });
    setFormError('');
    setFormOpen(true);
  };

  const openProfile = async (r) => {
    const res = await api.get(`/api/retailers/${r.id}`);
    setProfile(res.data);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setFormError('');
    try {
      if (editingId) {
        const { phone: _p, ...updatePayload } = formData;
        await api.put(`/api/retailers/${editingId}`, updatePayload);
      } else {
        await api.post('/api/retailers', formData);
      }
      setFormOpen(false);
      await fetchRetailers();
    } catch (err) {
      setFormError(err.response?.data?.detail || 'Failed to save retailer.');
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Retailer Management</h1>
          <p className="text-sm text-slate-500">
            {total} registered UP agri-input retailers linked to product price clusters
          </p>
        </div>
        <button
          type="button"
          onClick={openAdd}
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-emerald-800"
        >
          <Plus className="h-4 w-4" /> Add Retailer
        </button>
      </div>

      <search className="block rounded-xl border border-emerald-900/10 bg-white p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="relative sm:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <input
              type="search"
              aria-label="Search retailers"
              placeholder="Search shop name, owner, phone, or PIN..."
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
        </div>
      </search>

      <div className="rounded-xl border border-emerald-900/10 bg-white shadow-sm">
        <div tabIndex={0} role="region" aria-label="Retailers table" className="table-wrapper max-h-[65vh]">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-600">
                <th className="px-4 py-3">Shop & Owner</th>
                <th className="px-4 py-3">Phone</th>
                <th className="px-4 py-3">District / PIN</th>
                <th className="px-4 py-3">Language</th>
                <th className="px-4 py-3">Associated Clusters</th>
                <th className="px-4 py-3">Assigned Agent</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((r) => (
                <tr key={r.id} className="hover:bg-emerald-50/30">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{r.shop_name}</div>
                    <div className="text-xs text-slate-500">{r.owner_name}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-700">{r.phone}</td>
                  <td className="px-4 py-3 text-xs">
                    <div className="font-medium text-slate-800">{r.district}</div>
                    <div className="text-slate-500">PIN {r.pin_code}</div>
                  </td>
                  <td className="px-4 py-3 text-xs uppercase text-slate-600">{r.language}</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1">
                      {r.clusters?.slice(0, 2).map((c) => (
                        <span key={c.id} className="rounded bg-emerald-50 px-2 py-0.5 text-[11px] text-emerald-800">
                          #{c.id}
                        </span>
                      ))}
                      {(r.clusters?.length || 0) > 2 && (
                        <span className="text-[11px] text-slate-500">+{r.clusters.length - 2} more</span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs font-medium text-slate-700">
                    {r.assigned_agent || 'Unassigned'}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex gap-1.5">
                      <button
                        type="button"
                        onClick={() => openProfile(r)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-emerald-500"
                      >
                        <Eye className="h-3.5 w-3.5" /> Profile
                      </button>
                      <button
                        type="button"
                        onClick={() => openEdit(r)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-emerald-500"
                      >
                        <Edit2 className="h-3.5 w-3.5" /> Edit
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
          <span>
            Page {page} of {totalPages}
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

      {/* Add / Edit Retailer Modal */}
      <ModalDialog
        open={formOpen}
        onClose={() => setFormOpen(false)}
        title={editingId ? 'Edit Retailer' : 'Add New Retailer'}
        maxWidth="max-w-lg"
      >
        <form onSubmit={handleSave} className="space-y-4">
          {formError && (
            <div role="alert" className="rounded-lg bg-red-50 p-2.5 text-xs text-red-700">
              {formError}
            </div>
          )}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="ret-shop" className="mb-1 block text-xs font-medium text-slate-700">
                Shop Name
              </label>
              <input
                id="ret-shop"
                required
                value={formData.shop_name}
                onChange={(e) => setFormData({ ...formData, shop_name: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="ret-owner" className="mb-1 block text-xs font-medium text-slate-700">
                Owner Name
              </label>
              <input
                id="ret-owner"
                required
                value={formData.owner_name}
                onChange={(e) => setFormData({ ...formData, owner_name: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="ret-phone" className="mb-1 block text-xs font-medium text-slate-700">
                WhatsApp Phone
              </label>
              <input
                id="ret-phone"
                required
                disabled={Boolean(editingId)}
                value={formData.phone}
                onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100"
              />
            </div>
            <div>
              <label htmlFor="ret-pin" className="mb-1 block text-xs font-medium text-slate-700">
                PIN Code
              </label>
              <input
                id="ret-pin"
                required
                inputMode="numeric"
                pattern="\d{6}"
                value={formData.pin_code}
                onChange={(e) => setFormData({ ...formData, pin_code: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label htmlFor="ret-district" className="mb-1 block text-xs font-medium text-slate-700">
                District
              </label>
              <select
                id="ret-district"
                value={formData.district}
                onChange={(e) => setFormData({ ...formData, district: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="Lucknow">Lucknow</option>
                <option value="Barabanki">Barabanki</option>
                <option value="Sitapur">Sitapur</option>
                <option value="Kanpur">Kanpur</option>
              </select>
            </div>
            <div>
              <label htmlFor="ret-lang" className="mb-1 block text-xs font-medium text-slate-700">
                Language
              </label>
              <select
                id="ret-lang"
                value={formData.language}
                onChange={(e) => setFormData({ ...formData, language: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="hi">Hindi (hi)</option>
                <option value="en">English (en)</option>
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="rounded-xl border border-slate-300 px-4 py-2 text-sm"
            >
              Cancel
            </button>
            <button type="submit" className="rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white">
              Save Retailer
            </button>
          </div>
        </form>
      </ModalDialog>

      {/* Retailer Profile Modal */}
      <ModalDialog
        open={Boolean(profile)}
        onClose={() => setProfile(null)}
        title={profile ? `${profile.shop_name} (${profile.owner_name})` : ''}
        maxWidth="max-w-3xl"
      >
        {profile && (
          <div className="space-y-5 text-sm">
            <div className="grid grid-cols-2 gap-3 rounded-xl bg-slate-50 p-3 text-xs sm:grid-cols-4">
              <div>
                <div className="text-slate-500">Phone</div>
                <div className="font-semibold">{profile.phone}</div>
              </div>
              <div>
                <div className="text-slate-500">District / PIN</div>
                <div className="font-semibold">
                  {profile.district} ({profile.pin_code})
                </div>
              </div>
              <div>
                <div className="text-slate-500">Language</div>
                <div className="font-semibold uppercase">{profile.language}</div>
              </div>
              <div>
                <div className="text-slate-500">Assigned Agent</div>
                <div className="font-semibold text-emerald-800">{profile.assigned_agent || 'Unassigned'}</div>
              </div>
            </div>

            <div>
              <h3 className="mb-2 font-semibold text-slate-900">Associated Clusters</h3>
              <div className="flex flex-wrap gap-2">
                {profile.clusters?.map((c) => (
                  <span key={c.id} className="rounded-lg bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-800">
                    #{c.id} {c.label}
                  </span>
                ))}
              </div>
            </div>

            <div>
              <h3 className="mb-2 font-semibold text-slate-900">Purchase History ({profile.orders?.length || 0})</h3>
              {profile.orders?.length === 0 ? (
                <p className="text-xs text-slate-500">No orders placed yet.</p>
              ) : (
                <div className="space-y-2">
                  {profile.orders?.map((o) => (
                    <div key={o.id} className="flex items-center justify-between rounded-xl border border-slate-200 px-3 py-2 text-xs">
                      <div>
                        <span className="font-semibold text-slate-900">#{o.order_number}</span>
                        <span className="ml-2 text-slate-500">
                          {o.items?.map((it) => `${it.product_name} x${it.quantity}`).join(', ')}
                        </span>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="font-bold tabular-nums">Rs. {o.total}</span>
                        <span className="rounded bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
                          {o.status}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div>
              <h3 className="mb-2 font-semibold text-slate-900">Recent Conversations</h3>
              {profile.conversations?.length === 0 ? (
                <p className="text-xs text-slate-500">No WhatsApp conversations yet.</p>
              ) : (
                <div className="max-h-48 space-y-2 overflow-y-auto rounded-xl border border-slate-200 p-3 text-xs">
                  {profile.conversations[0]?.messages?.map((m) => (
                    <div
                      key={m.id}
                      className={`rounded-lg px-3 py-2 ${
                        m.direction === 'INBOUND' ? 'bg-slate-100 text-slate-800' : 'bg-emerald-50 text-emerald-950'
                      }`}
                    >
                      <span className="font-semibold">{m.direction === 'INBOUND' ? 'Retailer: ' : 'Gramik: '}</span>
                      <span className="whitespace-pre-line">{m.body}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </ModalDialog>
    </div>
  );
}
