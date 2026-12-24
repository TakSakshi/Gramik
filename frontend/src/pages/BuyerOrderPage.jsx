import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Lock, Minus, Plus, Search, ShoppingBag, Trash2 } from 'lucide-react';
import api from '../api/client';
import { useWebSocket } from '../context/WebSocketContext';

export default function BuyerOrderPage() {
  const { subscribe } = useWebSocket();
  const [retailers, setRetailers] = useState([]);
  const [selectedRetailerId, setSelectedRetailerId] = useState('');
  const [district, setDistrict] = useState('Lucknow');
  const [prices, setPrices] = useState([]);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [cart, setCart] = useState({}); // key: `${sku_id}-${location_id}` -> { item, quantity }
  const [priceNotice, setPriceNotice] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [lockedOrder, setLockedOrder] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');

  const loadRetailers = useCallback(async () => {
    const res = await api.get('/api/retailers', { params: { page_size: 120 } });
    const list = res.data.items || [];
    setRetailers(list);
    if (!selectedRetailerId && list.length > 0) {
      setSelectedRetailerId(String(list[0].id));
      setDistrict(list[0].district || 'Lucknow');
    }
  }, [selectedRetailerId]);

  const loadPrices = useCallback(async (distOverride = district) => {
    const res = await api.get('/api/prices', {
      params: {
        district: distOverride || undefined,
        page_size: 250,
        sort_by: 'product_name',
        sort_dir: 'asc',
      },
    });
    const rows = res.data.items || [];
    // Keep one entry per SKU (latest/primary dark store in district) for clean buyer catalog
    const uniqueBySku = [];
    const seen = new Set();
    for (const r of rows) {
      if (!seen.has(r.sku_id)) {
        seen.add(r.sku_id);
        uniqueBySku.push(r);
      }
    }
    setPrices(uniqueBySku);

    // Refresh cart unit prices with latest live prices before deal is locked
    setCart((prev) => {
      const next = { ...prev };
      let priceShifted = false;
      for (const key of Object.keys(next)) {
        const entry = next[key];
        const fresh = uniqueBySku.find((p) => p.sku_id === entry.item.sku_id);
        if (fresh) {
          if (Math.abs(fresh.current_price - entry.item.current_price) >= 0.01) {
            priceShifted = true;
          }
          next[key] = { ...entry, item: fresh };
        }
      }
      if (priceShifted) {
        setPriceNotice('Live market prices updated! Your unsubmitted cart bill reflects the latest current prices.');
      }
      return next;
    });
  }, [district]);

  useEffect(() => {
    loadRetailers();
  }, [loadRetailers]);

  useEffect(() => {
    loadPrices(district);
  }, [district, loadPrices]);

  useEffect(() => {
    return subscribe((msg) => {
      if (msg.event === 'price_update_completed') {
        loadPrices(district);
      }
    });
  }, [subscribe, district, loadPrices]);

  const filteredCatalog = useMemo(() => {
    return prices.filter((p) => {
      if (category && p.category !== category) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        return (
          p.product_name.toLowerCase().includes(q) ||
          p.sku_code.toLowerCase().includes(q) ||
          p.brand.toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [prices, search, category]);

  const setItemQty = (item, qty) => {
    const cleanQty = Math.max(0, Math.floor(Number(qty) || 0));
    const key = String(item.sku_id);
    setLockedOrder(null);
    setCart((prev) => {
      const next = { ...prev };
      if (cleanQty <= 0) {
        delete next[key];
      } else {
        next[key] = { item, quantity: cleanQty };
      }
      return next;
    });
  };

  const cartEntries = Object.values(cart);
  const finalBillTotal = cartEntries.reduce(
    (sum, { item, quantity }) => sum + item.current_price * quantity,
    0
  );

  const handleLockAndPlaceOrder = async (e) => {
    e.preventDefault();
    if (!selectedRetailerId || cartEntries.length === 0 || submitting) return;
    setSubmitting(true);
    setErrorMsg('');
    try {
      const res = await api.post('/api/orders', {
        retailer_id: Number(selectedRetailerId),
        district,
        items: cartEntries.map(({ item, quantity }) => ({
          sku_id: item.sku_id,
          quantity,
          location_id: item.location_id,
        })),
      });
      setLockedOrder(res.data);
      setCart({});
      setPriceNotice('');
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || 'Failed to place order.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Buyer Order Portal</h1>
          <p className="text-sm text-slate-500">
            Select products & quantities at live current prices. Once locked, future price changes will not affect your deal.
          </p>
        </div>

        <Link
          to="/orders"
          className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
        >
          View All Locked Orders
        </Link>
      </div>

      {priceNotice && (
        <div role="status" className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-medium text-amber-900">
          {priceNotice}
        </div>
      )}

      {errorMsg && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-800">
          {errorMsg}
        </div>
      )}

      {lockedOrder && (
        <div role="status" className="rounded-2xl border border-emerald-300 bg-emerald-50 p-5 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-6 w-6 text-emerald-700" />
              <div>
                <h2 className="text-base font-bold text-emerald-950">
                  Deal Locked & Order Placed: #{lockedOrder.order_number}
                </h2>
                <p className="text-xs text-emerald-800">
                  Locked for {lockedOrder.shop_name} ({lockedOrder.district}) at{' '}
                  {new Date(lockedOrder.locked_at).toLocaleString()} — Price changes will not affect this bill.
                </p>
              </div>
            </div>
            <div className="text-right">
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-700 px-3 py-1 text-xs font-semibold text-white">
                <Lock className="h-3.5 w-3.5" /> Locked Total: Rs. {lockedOrder.total.toLocaleString('en-IN')}
              </span>
            </div>
          </div>
          <div className="mt-3 flex flex-wrap gap-2 text-xs text-emerald-900">
            {lockedOrder.items?.map((it) => (
              <span key={it.id} className="rounded-lg bg-white px-2.5 py-1 font-medium shadow-xs">
                {it.product_name} × {it.quantity} @ Rs. {it.unit_price} = Rs. {it.subtotal}
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Buyer Selection & Live Product Catalog */}
        <div className="space-y-4 lg:col-span-8">
          <div className="grid grid-cols-1 gap-3 rounded-xl border border-emerald-900/10 bg-white p-4 shadow-sm sm:grid-cols-2">
            <div>
              <label htmlFor="buyer-select" className="mb-1 block text-xs font-medium text-slate-700">
                Select Buyer / Retailer
              </label>
              <select
                id="buyer-select"
                value={selectedRetailerId}
                onChange={(e) => {
                  setSelectedRetailerId(e.target.value);
                  const found = retailers.find((r) => String(r.id) === e.target.value);
                  if (found) setDistrict(found.district);
                }}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                {retailers.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.shop_name} ({r.owner_name}) — {r.district}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="buyer-district" className="mb-1 block text-xs font-medium text-slate-700">
                Pricing District Hub
              </label>
              <select
                id="buyer-district"
                value={district}
                onChange={(e) => setDistrict(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="Lucknow">Lucknow</option>
                <option value="Barabanki">Barabanki</option>
                <option value="Sitapur">Sitapur</option>
                <option value="Kanpur">Kanpur</option>
              </select>
            </div>
          </div>

          <search className="block rounded-xl border border-emerald-900/10 bg-white p-4 shadow-sm">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="relative sm:col-span-2">
                <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
                <input
                  type="search"
                  aria-label="Search crops or inputs to order"
                  placeholder="Search product, brand, or SKU..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 py-2 pl-9 pr-3 text-sm"
                />
              </div>
              <select
                aria-label="Filter catalog by category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="">All Categories</option>
                <option value="Fertilisers">Fertilisers</option>
                <option value="Seeds">Seeds</option>
                <option value="Crop Protection">Crop Protection</option>
                <option value="Crop Nutrition">Crop Nutrition</option>
              </select>
            </div>
          </search>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {filteredCatalog.map((item) => {
              const qty = cart[String(item.sku_id)]?.quantity || 0;
              return (
                <div
                  key={item.sku_id}
                  className={`flex flex-col justify-between rounded-xl border p-4 shadow-xs transition ${
                    qty > 0
                      ? 'border-emerald-500 bg-emerald-50/40'
                      : 'border-emerald-900/10 bg-white'
                  }`}
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-bold text-slate-900">{item.product_name}</h3>
                        <p className="text-xs text-slate-500">
                          {item.brand} • {item.pack_size} • {item.category}
                        </p>
                      </div>
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                        {item.dark_store}
                      </span>
                    </div>

                    <div className="mt-3 flex items-baseline gap-2">
                      <span className="text-lg font-bold tabular-nums text-emerald-800">
                        Rs. {item.current_price.toFixed(2)}
                      </span>
                      <span className="text-xs text-slate-500">/ {item.unit}</span>
                      {item.pct_change !== 0 && (
                        <span
                          className={`ml-auto rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                            item.pct_change > 0
                              ? 'bg-rose-50 text-rose-700'
                              : 'bg-emerald-100 text-emerald-800'
                          }`}
                        >
                          {item.pct_change > 0 ? `+${item.pct_change}%` : `${item.pct_change}%`}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="mt-4 flex items-center justify-between gap-2 border-t border-slate-100 pt-3">
                    <span className="text-xs font-medium text-slate-600">Order Qty:</span>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        aria-label={`Decrease quantity of ${item.product_name}`}
                        onClick={() => setItemQty(item, qty - 1)}
                        className="rounded-lg border border-slate-300 bg-white p-1.5 text-slate-700 hover:bg-slate-50"
                      >
                        <Minus className="h-3.5 w-3.5" />
                      </button>
                      <input
                        type="number"
                        min="0"
                        aria-label={`Quantity for ${item.product_name}`}
                        value={qty}
                        onChange={(e) => setItemQty(item, e.target.value)}
                        className="w-16 rounded-lg border border-slate-300 bg-white px-2 py-1 text-center text-sm font-semibold tabular-nums"
                      />
                      <button
                        type="button"
                        aria-label={`Increase quantity of ${item.product_name}`}
                        onClick={() => setItemQty(item, qty + 1)}
                        className="rounded-lg border border-emerald-600 bg-emerald-700 p-1.5 text-white hover:bg-emerald-800"
                      >
                        <Plus className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right: Final Bill & Price-Lock Checkout */}
        <form
          onSubmit={handleLockAndPlaceOrder}
          className="h-fit space-y-4 rounded-2xl border border-emerald-900/15 bg-white p-5 shadow-sm lg:sticky lg:top-20 lg:col-span-4"
        >
          <div className="flex items-center justify-between border-b border-slate-200 pb-3">
            <div className="flex items-center gap-2">
              <ShoppingBag className="h-5 w-5 text-emerald-700" />
              <h2 className="text-base font-bold text-slate-900">Final Bill Summary</h2>
            </div>
            <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
              {cartEntries.length} items
            </span>
          </div>

          {cartEntries.length === 0 ? (
            <p className="py-8 text-center text-xs text-slate-500">
              Select product quantities from the left to calculate your final bill at live current prices.
            </p>
          ) : (
            <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
              {cartEntries.map(({ item, quantity }) => {
                const sub = item.current_price * quantity;
                return (
                  <div
                    key={item.sku_id}
                    className="flex items-start justify-between gap-2 rounded-xl bg-slate-50 p-3 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="truncate font-semibold text-slate-900">{item.product_name}</div>
                      <div className="text-slate-500">
                        {quantity} × Rs. {item.current_price.toFixed(2)}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold tabular-nums text-slate-900">
                        Rs. {sub.toFixed(2)}
                      </span>
                      <button
                        type="button"
                        aria-label={`Remove ${item.product_name}`}
                        onClick={() => setItemQty(item, 0)}
                        className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <div className="space-y-2 border-t border-slate-200 pt-3">
            <div className="flex items-center justify-between text-xs text-slate-600">
              <span>Pricing Hub</span>
              <span className="font-semibold text-slate-800">{district}</span>
            </div>
            <div className="flex items-center justify-between text-base font-bold text-slate-900">
              <span>Final Bill Total</span>
              <span className="tabular-nums text-emerald-800">
                Rs. {finalBillTotal.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </span>
            </div>
          </div>

          <div className="flex items-start gap-2 rounded-xl bg-emerald-50 p-3 text-xs text-emerald-950">
            <Lock className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
            <span>
              <strong>Price-Lock Protection:</strong> Locking this deal freezes your quoted unit prices and final bill. Any future market price changes will not affect this order.
            </span>
          </div>

          <button
            type="submit"
            disabled={cartEntries.length === 0 || submitting}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-700 px-4 py-3 text-sm font-semibold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-50"
          >
            <Lock className="h-4 w-4" />
            {submitting ? 'Locking Deal...' : 'Lock Deal & Place Order'}
          </button>
        </form>
      </div>
    </div>
  );
}
