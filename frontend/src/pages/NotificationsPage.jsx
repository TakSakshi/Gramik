import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Bell, CheckCircle2, Send, Sprout, TriangleAlert } from 'lucide-react';
import api from '../api/client';
import { useWebSocket } from '../context/WebSocketContext';

export default function NotificationsPage() {
  const [searchParams] = useSearchParams();
  const { subscribe } = useWebSocket();
  const [twilioInfo, setTwilioInfo] = useState(null);
  const [retailers, setRetailers] = useState([]);
  const [products, setProducts] = useState([]);
  const [logs, setLogs] = useState([]);

  const initialRetailerId = searchParams.get('retailer_id') || '';
  const [recipientMode, setRecipientMode] = useState(initialRetailerId ? 'retailer' : 'group');
  const [selectedRetailerId, setSelectedRetailerId] = useState(initialRetailerId);
  const [customPhone, setCustomPhone] = useState('+91');
  const [district, setDistrict] = useState('Lucknow');
  const [language, setLanguage] = useState('hi');
  const [selectedSkuIds, setSelectedSkuIds] = useState([1, 2]);
  const [customMessage, setCustomMessage] = useState('');
  const [providerOverride, setProviderOverride] = useState('');
  const [sending, setSending] = useState(false);
  const [resultBanner, setResultBanner] = useState(null);

  const loadAll = useCallback(async () => {
    const [cfgRes, retRes, prodRes, logRes] = await Promise.all([
      api.get('/api/notifications/twilio-config'),
      api.get('/api/retailers', { params: { page_size: 120 } }),
      api.get('/api/products', { params: { page_size: 50 } }),
      api.get('/api/notifications', { params: { page_size: 30 } }),
    ]);
    setTwilioInfo(cfgRes.data);
    const rList = retRes.data.items || [];
    setRetailers(rList);
    if (!selectedRetailerId && rList.length > 0) {
      setSelectedRetailerId(String(rList[0].id));
    }
    if (recipientMode === 'group' && !(cfgRes.data?.alert_group_phones?.length > 0)) {
      setRecipientMode(cfgRes.data?.has_default_recipient ? 'sandbox' : 'retailer');
    }
    setProducts(prodRes.data.items || []);
    setLogs(logRes.data.items || []);
  }, [selectedRetailerId, recipientMode]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    return subscribe((msg) => {
      if (msg.event === 'new_price_alert') {
        api.get('/api/notifications', { params: { page_size: 30 } }).then((res) => {
          setLogs(res.data.items || []);
        });
      }
    });
  }, [subscribe]);

  const toggleSku = (id) => {
    setSelectedSkuIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleSend = async (e) => {
    e.preventDefault();
    setSending(true);
    setResultBanner(null);
    try {
      const payload = {
        sku_ids: selectedSkuIds,
        district,
        custom_message: customMessage || null,
        language,
        provider_override: providerOverride || null,
      };
      if (recipientMode === 'group') {
        payload.use_alert_group = true;
      } else if (recipientMode === 'retailer') {
        payload.retailer_id = Number(selectedRetailerId);
      } else if (recipientMode === 'sandbox') {
        payload.use_sandbox_default = true;
      } else {
        payload.phone = customPhone;
      }

      const res = await api.post('/api/notifications/send-crop-message', payload);
      setResultBanner({ ok: res.data.status !== 'FAILED', data: res.data });
      const logRes = await api.get('/api/notifications', { params: { page_size: 30 } });
      setLogs(logRes.data.items || []);
    } catch (err) {
      setResultBanner({
        ok: false,
        error: err.response?.data?.detail || 'Failed to send crop message.',
      });
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Customer Crop Messaging (Twilio WhatsApp)</h1>
          <p className="text-sm text-slate-500">
            Send live crop & agri-input rate updates and advisories directly to customers via WhatsApp
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold ${
              twilioInfo?.twilio_configured
                ? 'bg-emerald-100 text-emerald-800'
                : 'bg-amber-100 text-amber-800'
            }`}
          >
            <Sprout className="h-3.5 w-3.5" />
            Provider: {(twilioInfo?.active_provider || 'simulator').toUpperCase()}
            {twilioInfo?.twilio_configured ? ' (Twilio Ready)' : ' (Simulator Fallback)'}
          </span>
          <Link
            to="/settings"
            className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Provider Settings
          </Link>
        </div>
      </div>

      {resultBanner && (
        <div
          role="status"
          className={`rounded-xl border px-4 py-3 text-sm ${
            resultBanner.ok
              ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
              : 'border-rose-200 bg-rose-50 text-rose-900'
          }`}
        >
          {resultBanner.error ? (
            <div className="flex items-center gap-2 font-medium">
              <TriangleAlert className="h-4 w-4 shrink-0" /> {resultBanner.error}
            </div>
          ) : (
            <div className="space-y-1">
              <div className="flex items-center gap-2 font-semibold">
                {resultBanner.ok ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-700" />
                ) : (
                  <TriangleAlert className="h-4 w-4 text-rose-700" />
                )}
                <span>
                  Status: {resultBanner.data.status} via {resultBanner.data.provider.toUpperCase()}
                  {resultBanner.data.total_recipients > 1
                    ? ` (${resultBanner.data.sent_count}/${resultBanner.data.total_recipients} sent)`
                    : ` (ID: ${resultBanner.data.wa_message_id})`}
                </span>
              </div>
              {resultBanner.data.error_message && (
                <p className="text-xs text-rose-700">{resultBanner.data.error_message}</p>
              )}
            </div>
          )}
        </div>
      )}

      <form onSubmit={handleSend} className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Recipient & Crop Selection */}
        <div className="space-y-5 rounded-xl border border-emerald-900/10 bg-white p-6 shadow-sm lg:col-span-7">
          <fieldset className="space-y-2">
            <legend className="text-sm font-semibold text-slate-900">1. Select Customer Recipient</legend>
            <div className="flex flex-wrap gap-4 pt-1 text-sm">
              {twilioInfo?.alert_group_phones?.length > 0 && (
                <label className="inline-flex items-center gap-2 cursor-pointer font-medium text-emerald-900">
                  <input
                    type="radio"
                    name="recipientMode"
                    value="group"
                    checked={recipientMode === 'group'}
                    onChange={() => setRecipientMode('group')}
                    className="accent-emerald-700"
                  />
                  <span>WhatsApp Alert Group ({twilioInfo.alert_group_phones.length} numbers)</span>
                </label>
              )}
              {twilioInfo?.has_default_recipient && (
                <label className="inline-flex items-center gap-2 cursor-pointer">
                  <input
                    type="radio"
                    name="recipientMode"
                    value="sandbox"
                    checked={recipientMode === 'sandbox'}
                    onChange={() => setRecipientMode('sandbox')}
                    className="accent-emerald-700"
                  />
                  <span>Twilio Sandbox Customer</span>
                </label>
              )}
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="radio"
                  name="recipientMode"
                  value="retailer"
                  checked={recipientMode === 'retailer'}
                  onChange={() => setRecipientMode('retailer')}
                  className="accent-emerald-700"
                />
                <span>Registered Retailer</span>
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="radio"
                  name="recipientMode"
                  value="phone"
                  checked={recipientMode === 'phone'}
                  onChange={() => setRecipientMode('phone')}
                  className="accent-emerald-700"
                />
                <span>Custom WhatsApp Number</span>
              </label>
            </div>
          </fieldset>

          {recipientMode === 'retailer' && (
            <div>
              <label htmlFor="crop-retailer-select" className="mb-1 block text-xs font-medium text-slate-700">
                Choose Retailer
              </label>
              <select
                id="crop-retailer-select"
                value={selectedRetailerId}
                onChange={(e) => {
                  setSelectedRetailerId(e.target.value);
                  const found = retailers.find((r) => String(r.id) === e.target.value);
                  if (found) {
                    setDistrict(found.district);
                    setLanguage(found.language || 'hi');
                  }
                }}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                {retailers.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.shop_name} ({r.owner_name}) — {r.district} [{r.phone}]
                  </option>
                ))}
              </select>
            </div>
          )}

          {recipientMode === 'phone' && (
            <div>
              <label htmlFor="crop-custom-phone" className="mb-1 block text-xs font-medium text-slate-700">
                Customer WhatsApp Phone (with country code, e.g. +9198...)
              </label>
              <input
                id="crop-custom-phone"
                type="tel"
                required
                value={customPhone}
                onChange={(e) => setCustomPhone(e.target.value)}
                placeholder="+919876543210"
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="crop-district" className="mb-1 block text-xs font-medium text-slate-700">
                Price District
              </label>
              <select
                id="crop-district"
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

            <div>
              <label htmlFor="crop-lang" className="mb-1 block text-xs font-medium text-slate-700">
                Message Language
              </label>
              <select
                id="crop-lang"
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="hi">Hindi (Hinglish)</option>
                <option value="en">English</option>
              </select>
            </div>

            <div>
              <label htmlFor="crop-provider" className="mb-1 block text-xs font-medium text-slate-700">
                Delivery Channel
              </label>
              <select
                id="crop-provider"
                value={providerOverride}
                onChange={(e) => setProviderOverride(e.target.value)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="">Active Default ({twilioInfo?.active_provider || 'twilio'})</option>
                <option value="twilio">Twilio WhatsApp</option>
                <option value="simulator">Built-in Simulator</option>
              </select>
            </div>
          </div>

          <div>
            <div className="mb-2 text-sm font-semibold text-slate-900">
              2. Select Crops & Inputs to Include ({selectedSkuIds.length} selected)
            </div>
            <div className="grid max-h-56 grid-cols-1 gap-2 overflow-y-auto rounded-xl border border-slate-200 p-3 sm:grid-cols-2">
              {products.map((p) => (
                <label
                  key={p.id}
                  className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-emerald-50/60"
                >
                  <input
                    type="checkbox"
                    checked={selectedSkuIds.includes(p.id)}
                    onChange={() => toggleSku(p.id)}
                    className="h-4 w-4 accent-emerald-700"
                  />
                  <span className="font-medium text-slate-800">{p.name}</span>
                  <span className="ml-auto text-[10px] text-slate-500">{p.category}</span>
                </label>
              ))}
            </div>
          </div>
        </div>

        {/* Right: Custom Note & Send */}
        <div className="flex flex-col justify-between space-y-4 rounded-xl border border-emerald-900/10 bg-white p-6 shadow-sm lg:col-span-5">
          <div className="space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">3. Crop Advisory / Custom Note</h2>
            <div>
              <label htmlFor="crop-custom-note" className="mb-1 block text-xs font-medium text-slate-700">
                Optional message about crops, stock, or weather advisory
              </label>
              <textarea
                id="crop-custom-note"
                rows={5}
                value={customMessage}
                onChange={(e) => setCustomMessage(e.target.value)}
                placeholder="e.g. Rabi wheat & mustard seed fresh stock Lucknow hub par available hai. Bulk order par special discount!"
                className="w-full rounded-xl border border-slate-300 p-3 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>

            <div className="rounded-xl bg-emerald-50/70 p-3.5 text-xs text-emerald-950">
              <div className="font-semibold">Live Price Injection</div>
              <p className="mt-1 text-emerald-900/80">
                Selected crop/product prices are automatically pulled from PostgreSQL for{' '}
                <strong>{district}</strong> and formatted with interactive WhatsApp reply options.
              </p>
            </div>
          </div>

          <button
            type="submit"
            disabled={sending}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-700 px-5 py-3 text-sm font-semibold text-white shadow-sm hover:bg-emerald-800 disabled:opacity-60"
          >
            <Send className="h-4 w-4" />
            {sending ? 'Sending WhatsApp Message...' : 'Send Crop Update via WhatsApp'}
          </button>
        </div>
      </form>

      {/* Delivery Log Table */}
      <div className="rounded-xl border border-emerald-900/10 bg-white shadow-sm">
        <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-3.5">
          <Bell className="h-4 w-4 text-emerald-700" />
          <h2 className="text-sm font-semibold text-slate-900">Recent WhatsApp Delivery Log</h2>
        </div>
        <div tabIndex={0} role="region" aria-label="Notification delivery log" className="table-wrapper max-h-[45vh]">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 font-semibold uppercase tracking-wider text-slate-600">
                <th className="px-4 py-3">Time</th>
                <th className="px-4 py-3">Customer / Retailer</th>
                <th className="px-4 py-3">District</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Message</th>
                <th className="px-4 py-3">Error Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((nl) => (
                <tr key={nl.id} className="hover:bg-slate-50">
                  <td className="whitespace-nowrap px-4 py-3 text-slate-500">
                    {new Date(nl.sent_at).toLocaleString()}
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-900">{nl.shop_name}</div>
                    <div className="font-mono text-[11px] text-slate-500">{nl.retailer_phone}</div>
                  </td>
                  <td className="px-4 py-3 text-slate-700">{nl.district}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        nl.status === 'FAILED'
                          ? 'bg-rose-100 text-rose-800'
                          : 'bg-emerald-100 text-emerald-800'
                      }`}
                    >
                      {nl.status}
                    </span>
                  </td>
                  <td className="max-w-md whitespace-pre-line px-4 py-3 text-slate-700">{nl.message}</td>
                  <td className="max-w-xs px-4 py-3 text-rose-700">{nl.error_message || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
