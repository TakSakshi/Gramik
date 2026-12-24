import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Eye, Lock, Plus, Search, ShoppingCart } from 'lucide-react';
import api from '../api/client';
import ModalDialog from '../components/ModalDialog';
import { useWebSocket } from '../context/WebSocketContext';

const ORDER_STATUSES = ['CONFIRMED', 'PROCESSING', 'DISPATCHED', 'DELIVERED', 'CANCELLED'];

export default function OrdersPage() {
  const { subscribe } = useWebSocket();
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [selectedOrder, setSelectedOrder] = useState(null);

  const fetchOrders = useCallback(async () => {
    const res = await api.get('/api/orders', {
      params: {
        search: search || undefined,
        status: statusFilter || undefined,
        page_size: 50,
      },
    });
    setItems(res.data.items || []);
    setTotal(res.data.total || 0);
  }, [search, statusFilter]);

  useEffect(() => {
    fetchOrders();
  }, [fetchOrders]);

  useEffect(() => {
    return subscribe((msg) => {
      if (['price_update_completed', 'order_created'].includes(msg.event)) {
        fetchOrders();
        if (selectedOrder) {
          api.get(`/api/orders/${selectedOrder.id}`).then((r) => setSelectedOrder(r.data));
        }
      }
    });
  }, [subscribe, fetchOrders, selectedOrder]);

  const handleStatusChange = async (orderId, newStatus) => {
    await api.put(`/api/orders/${orderId}/status`, { status: newStatus });
    await fetchOrders();
    if (selectedOrder?.id === orderId) {
      const res = await api.get(`/api/orders/${orderId}`);
      setSelectedOrder(res.data);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Orders & Locked Deals</h1>
          <p className="text-sm text-slate-500">
            All placed deals lock prices at order confirmation—market changes do not alter locked totals ({total} total)
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <div className="inline-flex items-center gap-2 rounded-xl bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-800">
            <ShoppingCart className="h-4 w-4" /> {total} Orders
          </div>
          <Link
            to="/buyer-order"
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-emerald-800"
          >
            <Plus className="h-4 w-4" /> Place Buyer Order
          </Link>
        </div>
      </div>

      <search className="block rounded-xl border border-emerald-900/10 bg-white p-4 shadow-sm">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="relative sm:col-span-2">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <input
              type="search"
              aria-label="Search orders"
              placeholder="Search order #, shop name, or phone..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-xl border border-slate-300 py-2 pl-9 pr-3 text-sm"
            />
          </div>
          <select
            aria-label="Filter by order status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
          >
            <option value="">All Statuses</option>
            {ORDER_STATUSES.map((st) => (
              <option key={st} value={st}>
                {st}
              </option>
            ))}
          </select>
        </div>
      </search>

      <div className="rounded-xl border border-emerald-900/10 bg-white shadow-sm">
        <div tabIndex={0} role="region" aria-label="Orders table" className="table-wrapper max-h-[65vh]">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-600">
                <th className="px-4 py-3">Order ID</th>
                <th className="px-4 py-3">Retailer</th>
                <th className="px-4 py-3">Products & Qty</th>
                <th className="px-4 py-3">Locked Final Bill</th>
                <th className="px-4 py-3">Current Market Value</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Created</th>
                <th className="px-4 py-3 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((o) => {
                const diff = o.market_diff || 0;
                return (
                  <tr key={o.id} className="hover:bg-emerald-50/30">
                    <td className="px-4 py-3">
                      <div className="font-bold text-emerald-800">#{o.order_number}</div>
                      {o.price_locked && (
                        <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                          <Lock className="h-2.5 w-2.5" /> Price Locked
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{o.shop_name}</div>
                      <div className="text-xs text-slate-500">
                        {o.retailer_name} • {o.district}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      {o.items?.map((it) => (
                        <div key={it.id}>
                          {it.product_name} × {it.quantity} (@ Rs. {it.unit_price})
                        </div>
                      ))}
                    </td>
                    <td className="px-4 py-3 font-bold tabular-nums text-slate-900">
                      Rs. {o.total.toLocaleString('en-IN')}
                    </td>
                    <td className="px-4 py-3 text-xs tabular-nums">
                      <div className="font-medium text-slate-700">
                        Rs. {(o.current_market_total ?? o.total).toLocaleString('en-IN')}
                      </div>
                      {Math.abs(diff) >= 0.01 && (
                        <div className={diff > 0 ? 'font-semibold text-emerald-700' : 'text-slate-500'}>
                          {diff > 0
                            ? `Saved Rs. ${diff.toFixed(2)} (Deal Locked)`
                            : `Market down Rs. ${Math.abs(diff).toFixed(2)} (Deal Locked)`}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <select
                        aria-label={`Order status for ${o.order_number}`}
                        value={o.status}
                        onChange={(e) => handleStatusChange(o.id, e.target.value)}
                        className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold text-slate-800"
                      >
                        {ORDER_STATUSES.map((st) => (
                          <option key={st} value={st}>
                            {st}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {new Date(o.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedOrder(o)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:border-emerald-500"
                      >
                        <Eye className="h-3.5 w-3.5" /> View
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <ModalDialog
        open={Boolean(selectedOrder)}
        onClose={() => setSelectedOrder(null)}
        title={selectedOrder ? `Order #${selectedOrder.order_number}` : ''}
      >
        {selectedOrder && (
          <div className="space-y-4 text-sm">
            <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-900">
              <Lock className="h-4 w-4 shrink-0 text-emerald-700" />
              <span>
                <strong>Deal Price Locked:</strong> Unit prices were locked at{' '}
                {new Date(selectedOrder.locked_at || selectedOrder.created_at).toLocaleString()}. Later market price updates do not change this bill.
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3 rounded-xl bg-slate-50 p-3 text-xs">
              <div>
                <div className="text-slate-500">Retailer Shop</div>
                <div className="font-semibold">{selectedOrder.shop_name}</div>
              </div>
              <div>
                <div className="text-slate-500">Phone</div>
                <div className="font-semibold">{selectedOrder.retailer_phone}</div>
              </div>
              <div>
                <div className="text-slate-500">District</div>
                <div className="font-semibold">{selectedOrder.district}</div>
              </div>
              <div>
                <div className="text-slate-500">Status</div>
                <div className="font-semibold text-emerald-800">{selectedOrder.status}</div>
              </div>
            </div>

            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2">Product</th>
                  <th className="py-2">Qty</th>
                  <th className="py-2">Locked Price</th>
                  <th className="py-2">Live Market</th>
                  <th className="py-2 text-right">Locked Subtotal</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {selectedOrder.items?.map((it) => (
                  <tr key={it.id}>
                    <td className="py-2 font-medium">{it.product_name}</td>
                    <td className="py-2 tabular-nums">{it.quantity}</td>
                    <td className="py-2 font-semibold tabular-nums text-emerald-800">Rs. {it.unit_price}</td>
                    <td className="py-2 tabular-nums text-slate-500">
                      Rs. {it.current_market_price ?? it.unit_price}
                    </td>
                    <td className="py-2 text-right font-semibold tabular-nums">Rs. {it.subtotal}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div className="flex items-center justify-between border-t border-slate-200 pt-3">
              <span className="text-xs text-slate-500">
                Current Market Total: Rs. {(selectedOrder.current_market_total ?? selectedOrder.total).toLocaleString('en-IN')}
              </span>
              <span className="text-base font-bold text-slate-900">
                Locked Final Bill: Rs. {selectedOrder.total.toLocaleString('en-IN')}
              </span>
            </div>
          </div>
        )}
      </ModalDialog>
    </div>
  );
}
