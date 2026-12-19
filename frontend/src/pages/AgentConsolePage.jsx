import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Headphones, Send, UserCheck } from 'lucide-react';
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import api from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useWebSocket } from '../context/WebSocketContext';

const STATUS_BADGES = {
  WAITING_AGENT: 'bg-amber-100 text-amber-800',
  ACTIVE: 'bg-emerald-100 text-emerald-800',
  RESOLVED: 'bg-slate-200 text-slate-700',
  OPEN: 'bg-sky-100 text-sky-800',
};

export default function AgentConsolePage() {
  const { agent: currentUser } = useAuth();
  const { subscribe } = useWebSocket();
  const [agents, setAgents] = useState([]);
  const [selectedAgentId, setSelectedAgentId] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [conversations, setConversations] = useState([]);
  const [selectedConvId, setSelectedConvId] = useState(null);
  const [convDetail, setConvDetail] = useState(null);
  const [replyText, setReplyText] = useState('');
  const [sending, setSending] = useState(false);

  const fetchAgents = useCallback(async () => {
    const res = await api.get('/api/agents');
    const list = res.data || [];
    setAgents(list);
    if (!selectedAgentId && list.length > 0) {
      const own = list.find((a) => a.id === currentUser?.id && a.role === 'agent');
      const firstSales = list.find((a) => a.role === 'agent') || list[0];
      setSelectedAgentId(String((own || firstSales).id));
    }
  }, [currentUser?.id, selectedAgentId]);

  const fetchConversations = useCallback(async () => {
    const res = await api.get('/api/conversations', {
      params: {
        agent_id: selectedAgentId && selectedAgentId !== 'ALL' ? Number(selectedAgentId) : undefined,
        status: statusFilter || undefined,
      },
    });
    const list = res.data || [];
    setConversations(list);
    if (list.length > 0 && (!selectedConvId || !list.some((c) => c.id === selectedConvId))) {
      setSelectedConvId(list[0].id);
    }
  }, [selectedAgentId, statusFilter, selectedConvId]);

  const fetchConvDetail = useCallback(async (cid) => {
    if (!cid) {
      setConvDetail(null);
      return;
    }
    const res = await api.get(`/api/conversations/${cid}`);
    setConvDetail(res.data);
  }, []);

  useEffect(() => {
    fetchAgents();
  }, [fetchAgents]);

  useEffect(() => {
    fetchConversations();
  }, [fetchConversations]);

  useEffect(() => {
    if (selectedConvId) {
      fetchConvDetail(selectedConvId);
    }
  }, [selectedConvId, fetchConvDetail]);

  useEffect(() => {
    return subscribe((msg) => {
      if (['new_retailer_message', 'new_agent_conversation', 'agent_reply', 'conversation_resolved'].includes(msg.event)) {
        fetchAgents();
        fetchConversations();
        if (selectedConvId) {
          fetchConvDetail(selectedConvId);
        }
      }
    });
  }, [subscribe, fetchAgents, fetchConversations, fetchConvDetail, selectedConvId]);

  const activeAgentObj = agents.find((a) => String(a.id) === selectedAgentId);

  const handleSendReply = async (e) => {
    e.preventDefault();
    if (!replyText.trim() || !selectedConvId || sending) return;
    setSending(true);
    try {
      await api.post(`/api/conversations/${selectedConvId}/messages`, { body: replyText.trim() });
      setReplyText('');
      await Promise.all([fetchConvDetail(selectedConvId), fetchConversations(), fetchAgents()]);
    } finally {
      setSending(false);
    }
  };

  const handleResolve = async () => {
    if (!selectedConvId) return;
    await api.post(`/api/conversations/${selectedConvId}/resolve`);
    await Promise.all([fetchConvDetail(selectedConvId), fetchConversations(), fetchAgents()]);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Human Agent Console</h1>
          <p className="text-sm text-slate-500">
            Cluster-routed retailer support queues with live prices & 24-hour trends
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="agent-queue-select" className="text-xs font-medium text-slate-600">
            Viewing Queue:
          </label>
          <select
            id="agent-queue-select"
            value={selectedAgentId}
            onChange={(e) => setSelectedAgentId(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-medium"
          >
            <option value="ALL">All Agents</option>
            {agents
              .filter((a) => a.role === 'agent')
              .map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({a.waiting_conversations + a.active_conversations} open)
                </option>
              ))}
          </select>
        </div>
      </div>

      {/* Agent Summary Strip */}
      {activeAgentObj && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
          <div className="rounded-xl border border-emerald-900/10 bg-white p-3.5 shadow-sm sm:col-span-2">
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <UserCheck className="h-4 w-4 text-emerald-700" /> Agent Profile
            </div>
            <div className="mt-1 text-base font-bold text-slate-900">{activeAgentObj.name}</div>
            <div className="text-xs text-slate-500">
              {activeAgentObj.assigned_clusters_count} clusters • {activeAgentObj.total_retailers} retailers
            </div>
          </div>
          <div className="rounded-xl border border-emerald-900/10 bg-white p-3.5 shadow-sm">
            <div className="text-xs text-slate-500">Open</div>
            <div className="mt-1 text-xl font-bold tabular-nums text-slate-900">{activeAgentObj.open_conversations}</div>
          </div>
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3.5 shadow-sm">
            <div className="text-xs text-amber-800">Waiting</div>
            <div className="mt-1 text-xl font-bold tabular-nums text-amber-900">{activeAgentObj.waiting_conversations}</div>
          </div>
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5 shadow-sm">
            <div className="text-xs text-emerald-800">Active</div>
            <div className="mt-1 text-xl font-bold tabular-nums text-emerald-900">{activeAgentObj.active_conversations}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-sm">
            <div className="text-xs text-slate-500">Resolved</div>
            <div className="mt-1 text-xl font-bold tabular-nums text-slate-700">{activeAgentObj.resolved_conversations}</div>
          </div>
        </div>
      )}

      {/* 3-Panel Console */}
      <div className="grid min-h-[560px] grid-cols-1 overflow-hidden rounded-2xl border border-emerald-900/10 bg-white shadow-sm lg:grid-cols-12">
        {/* Queue List */}
        <div className="flex flex-col border-r border-slate-200 lg:col-span-4">
          <div className="flex gap-1 border-b border-slate-200 p-2.5 text-xs">
            {[
              { label: 'All', val: '' },
              { label: 'Waiting', val: 'WAITING_AGENT' },
              { label: 'Active', val: 'ACTIVE' },
              { label: 'Resolved', val: 'RESOLVED' },
            ].map((tab) => (
              <button
                key={tab.label}
                type="button"
                onClick={() => setStatusFilter(tab.val)}
                className={`flex-1 rounded-lg px-2 py-1.5 font-semibold transition ${
                  statusFilter === tab.val ? 'bg-emerald-700 text-white' : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex-1 divide-y divide-slate-100 overflow-y-auto max-h-[65vh]">
            {conversations.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-500">
                <Headphones className="mx-auto mb-2 h-6 w-6 text-slate-400" />
                No conversations in this queue.
              </div>
            ) : (
              conversations.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setSelectedConvId(c.id)}
                  className={`w-full p-3.5 text-left transition ${
                    c.id === selectedConvId ? 'bg-emerald-50 border-l-4 border-emerald-700' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-semibold text-slate-900">{c.shop_name}</span>
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${STATUS_BADGES[c.status] || 'bg-slate-100'}`}>
                      {c.status}
                    </span>
                  </div>
                  <div className="mt-0.5 text-xs text-slate-500">
                    {c.retailer_name} • {c.district} • {c.retailer_phone}
                  </div>
                  <p className="mt-1.5 line-clamp-2 text-xs text-slate-600">{c.latest_message}</p>
                </button>
              ))
            )}
          </div>
        </div>

        {/* Center Chat */}
        <div className="flex flex-col border-r border-slate-200 lg:col-span-5">
          {!convDetail ? (
            <div className="flex flex-1 items-center justify-center p-8 text-sm text-slate-500">
              Select a conversation to view history and reply.
            </div>
          ) : (
            <>
              <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-4 py-3">
                <div>
                  <div className="text-sm font-bold text-slate-900">{convDetail.shop_name}</div>
                  <div className="text-xs text-slate-500">
                    Agent: {convDetail.agent_name || 'Unassigned'} • {convDetail.district}
                  </div>
                </div>
                {convDetail.status !== 'RESOLVED' && (
                  <button
                    type="button"
                    onClick={handleResolve}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Resolve
                  </button>
                )}
              </div>

              <div className="flex-1 space-y-2.5 overflow-y-auto bg-slate-50/40 p-4 max-h-[50vh]">
                {convDetail.messages?.map((m) => {
                  const isInbound = m.direction === 'INBOUND';
                  return (
                    <div key={m.id} className={`flex ${isInbound ? 'justify-start' : 'justify-end'}`}>
                      <div
                        className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-sm shadow-xs ${
                          isInbound
                            ? 'rounded-tl-sm border border-slate-200 bg-white text-slate-900'
                            : 'rounded-tr-sm bg-emerald-700 text-white'
                        }`}
                      >
                        <div className="whitespace-pre-line">{m.body}</div>
                        <div className={`mt-1 text-[10px] ${isInbound ? 'text-slate-400' : 'text-emerald-100'}`}>
                          {new Date(m.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} • {m.delivery_status}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              <form onSubmit={handleSendReply} className="flex gap-2 border-t border-slate-200 bg-white p-3">
                <input
                  type="text"
                  aria-label="Reply to retailer"
                  placeholder="Type agent reply (delivered via WhatsApp provider)..."
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                      e.preventDefault();
                      handleSendReply(e);
                    }
                  }}
                  className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-emerald-600 focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={sending || !replyText.trim()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                >
                  <Send className="h-4 w-4" /> Send
                </button>
              </form>
            </>
          )}
        </div>

        {/* Right Context Sidebar */}
        <div className="flex flex-col divide-y divide-slate-200 overflow-y-auto bg-slate-50/40 p-4 space-y-4 lg:col-span-3 max-h-[65vh]">
          {convDetail && (
            <>
              <div>
                <h2 className="text-xs font-bold uppercase tracking-wider text-slate-500">Retailer Info</h2>
                <div className="mt-2 space-y-1 text-xs">
                  <div className="font-semibold text-slate-900">{convDetail.retailer_name}</div>
                  <div className="text-slate-600">{convDetail.retailer_phone}</div>
                  <div className="text-slate-600">
                    {convDetail.district} (PIN {convDetail.pin_code})
                  </div>
                </div>
              </div>

              <div className="pt-3">
                <h2 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">Relevant Clusters</h2>
                <div className="space-y-1.5">
                  {convDetail.associated_clusters?.map((cl) => (
                    <div key={cl.id} className="rounded-lg border border-emerald-200 bg-white px-2.5 py-1.5 text-xs">
                      <span className="font-semibold text-emerald-800">#{cl.id}</span> {cl.label}
                    </div>
                  ))}
                </div>
              </div>

              <div className="pt-3">
                <h2 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">24h Price Trend</h2>
                <div className="h-32 rounded-lg border border-slate-200 bg-white p-1.5">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={convDetail.price_trends_24h || []}>
                      <XAxis dataKey="time" hide />
                      <YAxis domain={['auto', 'auto']} width={35} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Line type="monotone" dataKey="price" stroke="#15803d" strokeWidth={2} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="pt-3">
                <h2 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">Current District Prices</h2>
                <div className="space-y-1">
                  {convDetail.current_prices?.slice(0, 6).map((p) => (
                    <div key={`${p.sku_id}-${p.dark_store}`} className="flex justify-between rounded bg-white px-2.5 py-1 text-xs">
                      <span className="truncate pr-2">{p.product_name}</span>
                      <span className="font-bold tabular-nums text-emerald-700">Rs. {p.price}</span>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
