import { useCallback, useEffect, useRef, useState } from 'react';
import { CheckCheck, MessageSquare, PhoneCall, Plus, Search, Send, Tag } from 'lucide-react';
import api from '../api/client';
import { useWebSocket } from '../context/WebSocketContext';

const QUICK_PHRASES = [
  'Namaste',
  'DAP ka rate',
  '1',
  '20',
  'status',
  'Agent se baat karni hai',
];

export default function SimulatorPage() {
  const { subscribe } = useWebSocket();
  const [retailers, setRetailers] = useState([]);
  const [search, setSearch] = useState('');
  const [selectedRetailerId, setSelectedRetailerId] = useState(null);
  const [chatData, setChatData] = useState(null);
  const [inputMsg, setInputMsg] = useState('');
  const [sending, setSending] = useState(false);
  const [newPhone, setNewPhone] = useState('');
  const [showNewPhone, setShowNewPhone] = useState(false);
  const messagesEndRef = useRef(null);

  const loadRetailers = useCallback(async () => {
    const res = await api.get('/api/chat/retailers', {
      params: { search: search || undefined, limit: 40 },
    });
    const list = res.data || [];
    setRetailers(list);
    if (!selectedRetailerId && list.length > 0) {
      setSelectedRetailerId(list[0].retailer_id);
    }
  }, [search, selectedRetailerId]);

  const loadConversation = useCallback(async (rid) => {
    if (!rid) return;
    const res = await api.get(`/api/chat/retailer/${rid}/conversation`);
    setChatData(res.data);
  }, []);

  useEffect(() => {
    loadRetailers();
  }, [loadRetailers]);

  useEffect(() => {
    if (selectedRetailerId) {
      loadConversation(selectedRetailerId);
    }
  }, [selectedRetailerId, loadConversation]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatData?.messages?.length]);

  // Listen for real-time agent replies and price alerts via WebSocket
  useEffect(() => {
    return subscribe((msg) => {
      if (['agent_reply', 'new_price_alert', 'conversation_resolved', 'new_retailer_message'].includes(msg.event)) {
        if (selectedRetailerId) {
          loadConversation(selectedRetailerId);
        }
        loadRetailers();
      }
    });
  }, [subscribe, selectedRetailerId, loadConversation, loadRetailers]);

  const sendMessage = async (textOverride) => {
    const msgBody = (textOverride ?? inputMsg).trim();
    if (!msgBody || !chatData?.retailer?.phone || sending) return;
    setSending(true);
    if (!textOverride) setInputMsg('');
    try {
      const res = await api.post('/api/chat/simulator/webhook', {
        phone: chatData.retailer.phone,
        message: msgBody,
      });
      setChatData(res.data);
      loadRetailers();
    } finally {
      setSending(false);
    }
  };

  const handleStartNewPhone = async (e) => {
    e.preventDefault();
    const cleaned = newPhone.trim();
    if (!cleaned) return;
    setSending(true);
    try {
      const res = await api.post('/api/chat/simulator/webhook', {
        phone: cleaned,
        message: 'Namaste',
      });
      setChatData(res.data);
      setSelectedRetailerId(res.data.retailer.id);
      setShowNewPhone(false);
      setNewPhone('');
      await loadRetailers();
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">WhatsApp Chat Simulator</h1>
          <p className="text-sm text-slate-500">
            Unified webhook pipeline for retailer onboarding, live rate queries, orders, and agent handover
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowNewPhone((v) => !v)}
          className="inline-flex items-center gap-2 rounded-xl bg-emerald-700 px-3.5 py-2 text-sm font-semibold text-white hover:bg-emerald-800"
        >
          <Plus className="h-4 w-4" /> Test New Retailer Onboarding
        </button>
      </div>

      {showNewPhone && (
        <form onSubmit={handleStartNewPhone} className="flex flex-wrap items-center gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-3">
          <label htmlFor="new-sim-phone" className="text-xs font-semibold text-emerald-900">
            New Phone (+91...):
          </label>
          <input
            id="new-sim-phone"
            required
            placeholder="+919876543210"
            value={newPhone}
            onChange={(e) => setNewPhone(e.target.value)}
            className="rounded-lg border border-emerald-300 bg-white px-3 py-1.5 text-sm"
          />
          <button type="submit" className="rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white">
            Send &quot;Namaste&quot;
          </button>
        </form>
      )}

      {/* 3-Column WhatsApp Layout */}
      <div className="grid h-[76vh] min-h-[560px] grid-cols-1 overflow-hidden rounded-2xl border border-emerald-900/15 bg-white shadow-sm lg:grid-cols-12">
        {/* Left: Retailer List */}
        <div className="flex flex-col border-r border-slate-200 lg:col-span-3">
          <div className="border-b border-slate-200 p-3">
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="search"
                aria-label="Search simulator retailers"
                placeholder="Search retailer..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-xs focus:border-emerald-600 focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <div className="flex-1 divide-y divide-slate-100 overflow-y-auto">
            {retailers.map((r) => {
              const active = r.retailer_id === selectedRetailerId;
              return (
                <button
                  key={r.retailer_id}
                  type="button"
                  onClick={() => setSelectedRetailerId(r.retailer_id)}
                  className={`w-full px-3.5 py-3 text-left transition ${
                    active ? 'bg-emerald-50 border-l-4 border-emerald-700' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-semibold text-slate-900">{r.shop_name}</span>
                    <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                      {r.district}
                    </span>
                  </div>
                  <div className="mt-0.5 text-xs text-slate-500">{r.phone}</div>
                  {r.last_message && (
                    <p className="mt-1 truncate text-xs text-slate-500">{r.last_message}</p>
                  )}
                </button>
              );
            })}
          </div>
        </div>

        {/* Center: WhatsApp Chat Window */}
        <div className="flex flex-col bg-[#efeae2] lg:col-span-6">
          {/* WhatsApp Header */}
          <div className="flex items-center justify-between bg-[#075e54] px-4 py-3 text-white">
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-full bg-emerald-500 font-bold text-white">
                {chatData?.retailer?.shop_name?.charAt(0) || 'G'}
              </div>
              <div>
                <div className="text-sm font-semibold">
                  {chatData?.retailer?.shop_name || 'Select a retailer'}
                </div>
                <div className="text-[11px] text-emerald-100">
                  {chatData?.retailer?.phone} • State: {chatData?.state} • Status: {chatData?.status}
                </div>
              </div>
            </div>
            {chatData?.agent && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-800/80 px-2.5 py-1 text-[11px]">
                <PhoneCall className="h-3 w-3" /> Agent: {chatData.agent.name}
              </span>
            )}
          </div>

          {/* Messages Feed */}
          <div className="flex-1 space-y-2.5 overflow-y-auto p-4">
            {!chatData?.messages?.length ? (
              <div className="mx-auto mt-10 max-w-sm rounded-xl bg-white/90 p-4 text-center text-xs text-slate-600 shadow-sm">
                <MessageSquare className="mx-auto mb-2 h-6 w-6 text-emerald-700" />
                Send a message as this retailer (e.g., &quot;DAP ka rate&quot; or &quot;Namaste&quot;) to interact with the Gramik bot.
              </div>
            ) : (
              chatData.messages.map((m) => {
                const isRetailer = m.direction === 'INBOUND';
                return (
                  <div key={m.id} className={`flex ${isRetailer ? 'justify-end' : 'justify-start'}`}>
                    <div
                      className={`max-w-[82%] rounded-2xl px-3.5 py-2 text-sm shadow-sm ${
                        isRetailer
                          ? 'rounded-tr-sm bg-[#d9fdd3] text-slate-900'
                          : 'rounded-tl-sm bg-white text-slate-900'
                      }`}
                    >
                      {!isRetailer && m.agent_id && (
                        <div className="mb-0.5 text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                          Human Agent Reply
                        </div>
                      )}
                      <div className="whitespace-pre-line break-words leading-relaxed">{m.body}</div>
                      <div className="mt-1 flex items-center justify-end gap-1 text-[10px] text-slate-500">
                        <span>{new Date(m.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                        <CheckCheck className="h-3 w-3 text-sky-600" />
                      </div>
                    </div>
                  </div>
                );
              })
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Quick-reply chips */}
          <div className="flex flex-wrap gap-1.5 border-t border-black/5 bg-[#f0f2f5] px-3 py-2">
            {QUICK_PHRASES.map((phrase) => (
              <button
                key={phrase}
                type="button"
                onClick={() => sendMessage(phrase)}
                className="rounded-full border border-emerald-700/20 bg-white px-2.5 py-1 text-xs font-medium text-emerald-800 hover:bg-emerald-50"
              >
                {phrase}
              </button>
            ))}
          </div>

          {/* Input bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="flex items-center gap-2 bg-[#f0f2f5] p-3"
          >
            <input
              type="text"
              aria-label="Send message as retailer"
              placeholder="Type WhatsApp message as retailer..."
              value={inputMsg}
              onChange={(e) => setInputMsg(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  sendMessage();
                }
              }}
              className="flex-1 rounded-full border border-slate-300 bg-white px-4 py-2 text-sm focus:border-emerald-600 focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending || !inputMsg.trim()}
              aria-label="Send message"
              className="flex h-10 w-10 items-center justify-center rounded-full bg-[#00a884] text-white transition hover:bg-[#008f6f] disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>

        {/* Right: Retailer Details & Live District Prices */}
        <div className="flex flex-col divide-y divide-slate-200 overflow-y-auto border-l border-slate-200 bg-slate-50/50 lg:col-span-3">
          <div className="p-4">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500">Retailer Profile</h2>
            {chatData?.retailer && (
              <div className="mt-2 space-y-1 text-xs">
                <div className="text-sm font-bold text-slate-900">{chatData.retailer.shop_name}</div>
                <div className="text-slate-600">Owner: {chatData.retailer.owner_name}</div>
                <div className="text-slate-600">
                  {chatData.retailer.district} (PIN {chatData.retailer.pin_code})
                </div>
                <div className="text-slate-600">Language: {chatData.retailer.language.toUpperCase()}</div>
              </div>
            )}
          </div>

          <div className="p-4">
            <h2 className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-500">
              <Tag className="h-3.5 w-3.5" /> Associated Clusters
            </h2>
            <div className="space-y-1.5">
              {chatData?.clusters?.map((c) => (
                <div key={c.id} className="rounded-lg border border-emerald-200 bg-white px-2.5 py-1.5 text-xs">
                  <div className="font-semibold text-emerald-900">#{c.id}</div>
                  <div className="text-slate-600">{c.label}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="p-4">
            <h2 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">
              Live District Prices
            </h2>
            <div className="space-y-1.5">
              {chatData?.district_prices?.slice(0, 6).map((p) => (
                <div key={`${p.sku_id}-${p.dark_store}`} className="flex items-center justify-between rounded-lg bg-white px-2.5 py-1.5 text-xs shadow-xs">
                  <span className="truncate pr-2 font-medium text-slate-800">{p.product_name}</span>
                  <span className="shrink-0 font-bold tabular-nums text-emerald-700">Rs. {p.price}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
