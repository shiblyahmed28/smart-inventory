import React, { useEffect, useState, useRef } from 'react';

const API = '/api';
const LABELS = {
  en: {
    title: 'AI Copilot',
    providerStatus: 'Ask me about stock, items, movements, valuation, reorders and forecasts.',
    stock: 'Stock', value: 'Valuation', movements: 'Movements', reorder: 'Reorder',
    summary: 'Summary', forecast: 'Forecast', fact: 'Fact', calculation: 'Calculation',
    placeholder: 'Ask a question about your inventory…',
    send: 'Send', sending: 'Sending…', thinking: 'Thinking…',
    empty: 'No questions yet. Try a suggested question below.',
    suggestions: ['What is the stock here?', 'What is the total stock value?', 'Am I below the reorder point?'],
    error: 'Error', retry: 'Retry',
    warehouse: 'Warehouse', item: 'Item (optional)',
    label: 'Label', scope: 'Scope', source: 'Source', change: 'change',
  },
  bn: {
    title: 'AI কোপিলট',
    providerStatus: 'আপনার ইনভেন্টরি সম্পর্কে জিজ্ঞাসা করুন।',
    stock: 'স্টক', value: 'মূল্যায়ন', movements: 'আন্দোলন', reorder: 'রিঅর্ডার',
    summary: 'সারসংক্ষেপ', forecast: 'ফোরকাস্ট', fact: 'সত্য', calculation: 'গণনা',
    placeholder: 'আপনার ইনভেন্টরি সম্পর্কে একটি প্রশ্ন জিজ্ঞাসা করুন…',
    send: 'পাঠান', sending: 'পাঠাচ্ছি…', thinking: 'চিন্তা করছি…',
    empty: 'কোনো প্রশ্ন এখনো নেই। নিচের প্রস্তাবনা থেকে একটি চেষ্টা করুন।',
    suggestions: ['এখানে স্টক কত?', 'মোট স্টকের মূল্য কত?', 'আমি কি রিঅর্ডার পয়েন্টের নিচে?'],
    error: 'ত্ৰুটি', retry: 'আবার চেষ্যা',
    warehouse: 'গুদাম', item: 'আইটেম (ঐচ্ছিক)',
    label: 'লেবেল', scope: 'সুযোগ্যতা', source: 'উৎস',
  },
};

function getCookie(name) {
  const m = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
  return m ? decodeURIComponent(m[2]) : '';
}

async function ensureCsrf() {
  if (!document.cookie.includes('csrftoken=')) {
    await fetch(`${API}/auth/csrf/`, { credentials: 'include' });
  }
}

async function apiFetch(path, opts = {}) {
  const method = (opts.method || 'GET').toUpperCase();
  const isForm = typeof FormData !== 'undefined' && opts.body instanceof FormData;
  const headers = { ...(isForm ? {} : { 'Content-Type': 'application/json' }), ...(opts.headers || {}) };
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const token = getCookie('csrftoken');
    if (token) headers['X-CSRFToken'] = token;
  }
  let res = await fetch(`${API}${path}`, { ...opts, credentials: 'include', headers });
  if (res.status === 403 && !headers['X-CSRFToken']) {
    await ensureCsrf();
    res = await fetch(`${API}${path}`, { ...opts, credentials: 'include',
      headers: { ...headers, 'X-CSRFToken': getCookie('csrftoken') } });
  }
  const content = res.headers.get('content-type') || '';
  const body = content.includes('application/json') ? await res.json().catch(() => ({})) : await res.text();
  if (!res.ok) {
    const detail = body?.detail || (typeof body === 'string' ? body : res.statusText);
    throw new Error(detail || res.statusText);
  }
  return body;
}

const LABEL_COLORS = {
  FACT: { bg: '#e8f7ff', fg: '#175f7c' },
  CALCULATION: { bg: '#f5ffe8', fg: '#3a6b1f' },
  SUMMARY: { bg: '#f0f1ff', fg: '#3730a3' },
  FORECAST: { bg: '#fff5f0', fg: '#9a2a00' },
};

function LabelBadge({ label, lang }) {
  if (!label) return null;
  const key = label in LABEL_COLORS ? label : 'SUMMARY';
  const c = LABEL_COLORS[key];
  const text = { en: label, bn: (label === 'FACT' ? 'truth' : label === 'CALCULATION' ? 'গণনা' : label === 'SUMMARY' ? 'সারসংক্ষেপ' : key === 'FORECAST' ? 'ফোরকাস্ট' : key) }[lang] || label;
  return <span className="status" style={{ background: c.bg, color: c.fg }}>{text}</span>;
}

function CopilotMessage({ msg, lang }) {
  const L = LABELS[lang] || LABELS.en;
  const isUser = msg.role === 'user';
  return (
    <div className={`copilot-msg ${isUser ? 'user' : 'assistant'}`}>
      {!isUser && msg.label && <LabelBadge label={msg.label} lang={lang} />}
      <div className="copilot-bubble">{msg.content}</div>
      {!isUser && msg.scope && msg.scope.warehouse &&
        <div className="copilot-scope"><small>{L.scope}: {msg.scope.warehouse}{msg.scope.organization && ` • ${L.source}`}</small></div>}
      {!isUser && msg.tool_calls && msg.tool_calls.length > 0 && (
        <div className="copilot-tools">
          {msg.tool_calls.map((tc, i) => (
            <div key={i} className="copilot-tool">
              <small>{tc.name}</small>
              <pre>{JSON.stringify(tc.arguments || {}, null, 0)}</pre>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function AiCopilot() {
  const lang = localStorage.getItem('lang') || 'en';
  const L = LABELS[lang] || LABELS.en;
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [warehouses, setWarehouses] = useState([]);
  const [selectedWarehouse, setSelectedWarehouse] = useState('');
  const [provider, setProvider] = useState(null);
  const [showSuggestions, setShowSuggestions] = useState(true);
  const listRef = useRef(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const wh = await apiFetch('/warehouses/');
        if (!cancelled) setWarehouses(wh);
      } catch (e) { /* keep going; warehouse selection optional */ }
      try {
        const st = await apiFetch('/ai/provider/status/');
        if (!cancelled) setProvider(st);
      } catch (e) { /* non-fatal */ }
    })();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages]);

  const sendMessage = async (content) => {
    if (!content.trim() && !selectedWarehouse) return;
    const payload = { messages: [...messages, { role: 'user', content }].slice(-20) };
    if (selectedWarehouse) payload.warehouse_id = selectedWarehouse;
    setLoading(true); setError(''); setShowSuggestions(false);
    setMessages((prev) => [...prev, { role: 'user', content }]);
    try {
      const res = await apiFetch('/ai/chat/', { method: 'POST', body: JSON.stringify(payload) });
      setMessages((prev) => [...prev, {
        role: 'assistant', content: res.reply, label: res.label,
        tool_calls: res.tool_calls, scope: res.scope, is_fallback: res.is_fallback,
      }]);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const onSend = (e) => { e.preventDefault(); sendMessage(input); setInput(''); };

  const scopeName = (id) => {
    const w = warehouses.find((x) => String(x.id) === String(id));
    return w ? `${w.code} · ${w.name_en}` : id;
  };

  if (error && messages.length === 0 && !selectedWarehouse) {
    // fall through to render with error banner
  }

  return (
    <div className="copilot-page">
      <div className="panel">
        <div className="panel-head"><h3>{L.title}</h3>
          {provider && <span className="muted small">{provider.is_mock ? 'Mock (offline)' : provider.provider}</span>}
        </div>
        <p className="muted small">{L.providerStatus}</p>

        {!selectedWarehouse ? (
          <div className="form-grid" style={{ gridTemplateColumns: '1fr auto' }}>
            <select value={selectedWarehouse} onChange={(e) => setSelectedWarehouse(e.target.value)}>
              <option value="">{L.warehouse}…</option>
              {warehouses.map((w) => <option key={w.id} value={w.id}>{w.code} · {w.name_en}</option>)}
            </select>
          </div>
        ) : (
          <div className="muted small">{L.warehouse}: {scopeName(selectedWarehouse)}
            <button className="link-button" onClick={() => setSelectedWarehouse('')}>  {L.change}</button></div>
        )}

        <div className="copilot-list" ref={listRef}>
          {messages.map((m, i) => <CopilotMessage key={i} msg={m} lang={lang} />)}
          {messages.length === 0 && !loading && (
            <div className="empty">{L.empty}
              <div className="actions" style={{ marginTop: 12 }}>{L.suggestions.map((s, i) =>
              <button key={i} className="mini" disabled={!selectedWarehouse} onClick={() => selectedWarehouse && sendMessage(s)}>{s}</button>)}</div>
            </div>
          )}
          {loading && <div className="copilot-msg assistant"><div className="copilot-bubble muted">{L.thinking}…</div></div>}
        </div>
        {error && <div className="alert danger">{L.error}: {error}</div>}

        <form className="actions" onSubmit={onSend} style={{ marginTop: 12 }}>
          <input className="wide" value={input} placeholder={L.placeholder}
            onChange={(e) => setInput(e.target.value)} disabled={loading || !selectedWarehouse} />
          <button className="primary" type="submit" disabled={loading || !input.trim() || !selectedWarehouse}>
            {loading ? L.sending : L.send}
          </button>
        </form>
        <p className="muted small" style={{ marginTop: 8 }}>
          {L.fact}, {L.calculation}, {L.forecast}, {L.summary}. {L.scope}
        </p>
      </div>
    </div>
  );
}
