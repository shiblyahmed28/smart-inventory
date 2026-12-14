import React, { useEffect, useRef, useState } from 'react';

const INTELLIGENCE_TOOLS = [
  'get_forecast', 'get_stockout_predictions', 'get_reorder_recommendations',
  'get_anomalies', 'get_cycle_count_priority', 'get_audit_insights', 'get_reports',
];

const API = '/api';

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

const LABELS = {
  en: {
    title: 'AI Inventory Assistant',
    placeholder: 'Ask about stock, items, forecasts, or request actions...',
    send: 'Send',
    sending: 'Thinking…',
    thinking: 'Analyzing your request…',
    retry: 'Retry',
    error: 'Error',
    emptyTitle: 'Inventory Assistant',
    empty: 'Ask me about your inventory — stock levels, items, forecasts, reorders, anomalies, or to prepare stock movements.',
    suggestionGenerate: 'Generate suggestions',
    warehouse: 'Warehouse',
    change: 'Change',
    toolResults: 'Tool Results',
    result: 'Result',
    proposal: 'Action Proposal',
    requiresConfirmation: 'This action requires confirmation before execution.',
    confirmAction: 'Confirm & Execute',
    cancelAction: 'Cancel',
    confirmed: 'Confirmed',
    pending: 'Pending Review',
    executed: 'Executed',
    blocked: 'Blocked',
    rejected: 'Rejected',
    cancelled: 'Cancelled',
    executionReceipt: 'Execution Receipt',
    transactionNumber: 'Transaction #',
    transactionType: 'Transaction Type',
    executedBy: 'Executed by',
    executedAt: 'Executed at',
    viewProposal: 'View Proposal',
    toolCall: 'Tool call',
    output: 'Output',
    warning: 'Warning',
    permissionDenied: 'Permission Denied',
    permissionDeniedMsg: 'You do not have permission to perform this action.',
  },
  bn: {
    title: 'আইআই ইনভেন্টরি সহকারী',
    placeholder: 'স্টক, আইটেম, ফোরকাস্ট বা স্টক আন্দোলন সম্পর্কে জিজ্ঞাসা করুন...',
    send: 'পাঠান',
    sending: 'চিন্তা করছি…',
    thinking: 'আপনার অনুরোধ বিশ্লেষণ করছি…',
    retry: 'আবার চেষ্যা',
    error: 'ত্ৰুটি',
    emptyTitle: 'ইনভেন্টরি সহকারী',
    empty: 'আপনার ইনভেন্টরি সম্পর্কে জিজ্ঞাসা করুন — স্টক স্তর, আইটেম, ফোরকাস্ট, রিঅর্ডার, অ্যানোমালি, বা স্টক স্থানান্তর প্রস্তুত করতে।',
    suggestionGenerate: 'পরামর্শ তৈরি করুন',
    warehouse: 'গুদাম',
    change: 'পরিবর্তন',
    toolResults: 'টুল ফলাফল',
    result: 'ফলাফল',
    proposal: 'একশন প্রস্তাতি',
    requiresConfirmation: 'এই কার্যকলাপটি নির্বাচন আগে নিশ্চিতকরণ প্রয়োজন।',
    confirmAction: 'নিশ্চিতকরণ এবং কার্যান্বয়ন',
    cancelAction: 'বাতিল',
    confirmed: 'নিশ্চিত',
    pending: ' পর্যালোচনার অপেক্ষায়',
    executed: 'কার্যান্বাগত',
    blocked: 'ব্লক',
    rejected: 'প্রত্যাখ্যাত',
    cancelled: 'বাতিল',
    executionReceipt: 'কার্যান্বয় রসিদ',
    transactionNumber: 'লেনদেন #',
    transactionType: 'লেনদেনের ধরন',
    executedBy: 'এনার দ্বারা',
    executedAt: 'তারিখ',
    viewProposal: 'প্রস্তাতি দেখুন',
    toolCall: 'টুল কল',
    output: 'আউটপুট',
    warning: 'সতর্কতা',
    permissionDenied: 'অনুমতি অগ্রাহ্য',
    permissionDeniedMsg: 'আপনার এই কাজটি সম্পাদনের অনুমতি নেই।',
  },
};

const LABEL_COLORS = {
  FACT: { bg: '#e8f7ff', fg: '#175f7c' },
  CALCULATION: { bg: '#f5ffe8', fg: '#3a6b1f' },
  SUMMARY: { bg: '#f0f1ff', fg: '#3730a3' },
  FORECAST: { bg: '#fff5f0', fg: '#9a2a00' },
  PROPOSAL: { bg: '#fff0f7', fg: '#ad1457' },
  ALERT: { bg: '#fff5f0', fg: '#c2410b' },
  RECOMMENDATION: { bg: '#f0fdf4', fg: '#15803d' },
  ERROR: { bg: '#ffe7eb', fg: '#8b2030' },
};

function LabelBadge({ label, lang }) {
  if (!label) return null;
  const key = label in LABEL_COLORS ? label : 'SUMMARY';
  const c = LABEL_COLORS[key];
  const text = (label === 'FACT' ? (lang === 'bn' ? 'Truth' : 'FACT') :
    label === 'CALCULATION' ? (lang === 'bn' ? 'গণনা' : 'CALCULATION') :
    label === 'SUMMARY' ? (lang === 'bn' ? 'সারসংক্ষেপ' : 'SUMMARY') :
    label === 'FORECAST' ? (lang === 'bn' ? 'ফোরকাস্ট' : 'FORECAST') :
    label === 'RECOMMENDATION' ? (lang === 'bn' ? 'পরামর্শ' : 'RECOMMENDATION') :
    label === 'PROPOSAL' ? (lang === 'bn' ? 'প্রস্তাতি' : 'PROPOSAL') :
    label === 'ALERT' ? (lang === 'bn' ? 'সতর্কতা' : 'ALERT') :
    label === 'ERROR' ? (lang === 'bn' ? 'ত্রুটি' : 'ERROR') : label);
  return <span className="status" style={{ background: c.bg, color: c.fg }}>{text}</span>;
}

function StatusPill({ status, lang }) {
  const L = LABELS[lang] || LABELS.en;
  const tones = {
    PENDING: 'warning', CONFIRMED: 'good', EXECUTED: 'good',
    REJECTED: 'danger', CANCELLED: 'bad',
  };
  const tone = tones[status] || 'bad';
  return <span className={`status ${tone}`}>{L[status.toLowerCase()] || status}</span>;
}

const STATUS_TEXT = {
  en: { pending: 'Pending Review', confirmed: 'Confirmed', executed: 'Executed', blocked: 'Blocked', rejected: 'Rejected', cancelled: 'Cancelled' },
  bn: { pending: 'পর্যালোচনার অপেক্ষায়', confirmed: 'নিশ্চিত', executed: 'কার্যান্বাগত', blocked: 'ব্লক', rejected: 'প্রত্যাখ্যাত', cancelled: 'বাতিল' },
};

function IntelligenceResultCard({ result, toolName, lang }) {
  if (!result || typeof result !== 'object') return null;
  const L = LABELS[lang] || LABELS.en;

  const renderForecast = (r) => {
    const p = r.prediction || {};
    return (
      <div className="intelligence-result">
        <div className="field"><small className="muted">Risk Level</small> <strong>{p.risk_level || p.risk || 'N/A'}</strong></div>
        {p.days_of_cover !== undefined && <div className="field"><small className="muted">Days of Cover</small> {p.days_of_cover}</div>}
        {p.confidence !== undefined && <div className="field"><small className="muted">Confidence</small> {p.confidence}</div>}
        {p.cause && <div className="field"><small className="muted">Cause</small> {p.cause}</div>}
      </div>
    );
  };

  const renderReorder = (r) => {
    const items = (r.items || r.recommendations || []);
    if (!items.length) return <div className="muted small">No reorder recommendations</div>;
    return (
      <div className="intelligence-result">
        {items.slice(0, 5).map((it, i) => (
          <div key={i} className="intelligence-row">
            <strong>{it.sku || it.item || it.item_id}</strong>
            <div className="muted small">{it.reason || it.rationale || ''}</div>
            {it.recommended_quantity !== undefined && <div className="muted small">Qty: {it.recommended_quantity}</div>}
          </div>
        ))}
        {items.length > 5 && <small className="muted">…and {items.length - 5} more</small>}
      </div>
    );
  };

  const renderAnomalies = (r) => {
    const items = (r.items || r.anomalies || []);
    if (!items.length) return <div className="muted small">No anomalies detected</div>;
    return (
      <div className="intelligence-result">
        {items.slice(0, 5).map((it, i) => (
          <div key={i} className="intelligence-row">
            <strong>{it.sku || it.item || it.item_id}</strong>
            <div className="muted small">{it.description || it.reason || JSON.stringify(it)}</div>
          </div>
        ))}
      </div>
    );
  };

  const renderReports = (r) => {
    const report = r.report || {};
    return (
      <div className="intelligence-result">
        {report.title && <div className="field"><small className="muted">Report</small> <strong>{report.title}</strong></div>}
        {report.summary && <div className="field"><small className="muted">Summary</small> {report.summary}</div>}
        {report.items && <div className="field"><small className="muted">Items</small> {report.items.length}</div>}
      </div>
    );
  };

  const renderGeneric = (r) => {
    const keys = Object.keys(r).filter(k => k !== toolName);
    return (
      <div className="intelligence-result">
        {keys.slice(0, 6).map(k => (
          <div key={k} className="field"><small className="muted">{k}</small> {typeof r[k] === 'object' ? JSON.stringify(r[k]) : String(r[k])}</div>
        ))}
      </div>
    );
  };

  if (toolName === 'get_stockout_predictions') return renderForecast(result);
  if (toolName === 'get_reorder_recommendations') return renderReorder(result);
  if (toolName === 'get_anomalies') return renderAnomalies(result);
  if (toolName === 'get_reports') return renderReports(result);
  if (toolName === 'get_forecast') return renderForecast(result);
  return renderGeneric(result);
}

function ToolCallCard({ call, lang }) {
  const L = LABELS[lang] || LABELS.en;
  const isProposal = call.ok && call.result?.proposal_id;
  const hasError = !call.ok;

  return (
    <div className={`tool-call-card ${hasError ? 'error' : ''} ${isProposal ? 'proposal' : ''}`}>
      <div className="tool-call-header">
        <LabelBadge label={call.result?.source_label || 'FACT'} lang={lang} />
        <code className="tool-name">{call.request?.name || L.toolCall}</code>
        {call.elapsed_ms !== undefined && <small className="muted">{call.elapsed_ms}ms</small>}
      </div>
      {call.request?.arguments && (
        <pre className="tool-args">{JSON.stringify(call.request.arguments, null, 0)}</pre>
      )}
      {hasError && call.result?.error && (
        <div className="alert danger" role="alert">{call.result.error}</div>
      )}
      {isProposal && (
        <ActionProposalCard proposal={call.result.proposal} proposalId={call.result.proposal_id} lang={lang} />
      )}
      {call.result?.result && !isProposal && (
        INTELLIGENCE_TOOLS.includes(call.request?.name || '') ? (
          <IntelligenceResultCard result={call.result.result} toolName={call.request?.name} lang={lang} />
        ) : (
          <pre className="tool-result">{JSON.stringify(call.result.result, null, 0)}</pre>
        )
      )}
      {call.result?.error && !hasError && (
        <div className="alert danger">{call.result.error}</div>
      )}
    </div>
  );
}

function ActionProposalCard({ proposal, proposalId, lang }) {
  const L = LABELS[lang] || LABELS.en;
  const [confirming, setConfirming] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [executing, setExecuting] = useState(false);
  const [error, setError] = useState('');
  const [receipt, setReceipt] = useState(null);

  const handleConfirm = async () => {
    setConfirming(true); setError('');
    try {
      await apiFetch(`/agent/proposals/${proposalId}/confirm/`);
      setConfirmed(true);
    } catch (e) {
      setError(e.message);
    } finally {
      setConfirming(false);
    }
  };

  const handleExecute = async () => {
    setExecuting(true); setError('');
    try {
      const res = await apiFetch(`/agent/proposals/${proposalId}/execute/`);
      setReceipt(res.execution_receipt);
    } catch (e) {
      setError(e.message);
    } finally {
      setExecuting(false);
    }
  };

  const body = proposal?.proposal?.body || {};

  return (
    <div className="proposal-card">
      <div className="proposal-header">
        <div className="proposal-meta">
          <strong>{L.proposal}</strong>
          <span className="muted">{proposal?.proposal?.tool_name || proposal?.tool_name}</span>
        </div>
        {proposal?.blocking_errors && proposal.blocking_errors.length > 0 && (
          <div className="alert danger">
            {L.blocked}: {proposal.blocking_errors.join(', ')}
          </div>
        )}
        {proposal?.warnings && proposal.warnings.length > 0 && (
          <div className="alert warning">
            {L.warning}: {proposal.warnings.join(', ')}
          </div>
        )}
      </div>

      {body.warehouse_id && (
        <div className="proposal-field"><small className="muted">{L.warehouse}:</small> {body.warehouse_id}</div>
      )}
      {body.item_id && (
        <div className="proposal-field"><small className="muted">Item:</small> {body.item_id}</div>
      )}
      {body.quantity && (
        <div className="proposal-field"><small className="muted">Quantity:</small> {body.quantity}</div>
      )}
      {body.operation && (
        <div className="proposal-field"><small className="muted">Operation:</small> {body.operation}</div>
      )}

      {proposal?.blocking_errors && proposal.blocking_errors.length > 0 ? (
        <button className="secondary" disabled>{L.blocked}</button>
      ) : confirmed ? (
        executing ? (
          <button className="primary" disabled>{L.executing || 'Executing…'}</button>
        ) : receipt ? (
          <ExecutionReceipt receipt={receipt} lang={lang} />
        ) : (
          <button className="primary" onClick={handleExecute}>{L.confirmAction}</button>
        )
      ) : (
        <button className="primary" onClick={handleConfirm} disabled={confirming || proposal?.blocking_errors?.length}>
          {confirming ? '…' : L.confirmAction}
        </button>
      )}

      {error && <div className="alert danger small">{error}</div>}
    </div>
  );
}

function ExecutionReceipt({ receipt, lang }) {
  const L = LABELS[lang] || LABELS.en;
  if (!receipt) return null;
  return (
    <div className="receipt-card">
      <div className="receipt-header">
        <strong>{L.executionReceipt}</strong>
        <LabelBadge label="EXECUTED" lang={lang} />
      </div>
      {receipt.transaction_number && (
        <div className="receipt-field"><small className="muted">{L.transactionNumber}</small> {receipt.transaction_number}</div>
      )}
      {receipt.transaction_type && (
        <div className="receipt-field"><small className="muted">{L.transactionType}</small> {receipt.transaction_type}</div>
      )}
      {receipt.executed_by && (
        <div className="receipt-field"><small className="muted">{L.executedBy}</small> {receipt.executed_by}</div>
      )}
      {receipt.executed_at && (
        <div className="receipt-field"><small className="muted">{L.executedAt}</small> {receipt.executed_at}</div>
      )}
    </div>
  );
}

function AssistantMessage({ msg, lang }) {
  const L = LABELS[lang] || LABELS.en;
  return (
    <div className="assistant-msg">
      {msg.content && <div className="msg-content">{msg.content}</div>}
      {msg.is_fallback && <div className="alert warning small">{L.permissionDeniedMsg}</div>}
      {msg.tool_calls && msg.tool_calls.length > 0 && (
        <div className="tool-results">
          <small className="muted">{L.toolResults}</small>
          {msg.tool_calls.map((tc, i) => (
            <ToolCallCard key={i} call={tc} lang={lang} />
          ))}
        </div>
      )}
    </div>
  );
}

function UserMessage({ content }) {
  return <div className="user-msg">{content}</div>;
}

export default function AIAssistantPanel() {
  const lang = localStorage.getItem('lang') || 'en';
  const L = LABELS[lang] || LABELS.en;
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [warehouses, setWarehouses] = useState([]);
  const [selectedWarehouse, setSelectedWarehouse] = useState('');
  const [retryKey, setRetryKey] = useState('');
  const listRef = useRef(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const wh = await apiFetch('/warehouses/');
        if (!cancelled) setWarehouses(wh);
      } catch (e) { /* warehouse selection optional */ }
    })();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' });
  }, [messages, loading]);

  const sendMessage = async (content) => {
    if (!content.trim()) return;
    const payload = { message: content };
    if (selectedWarehouse) payload.warehouse_id = selectedWarehouse;
    if (retryKey) payload.retry_key = retryKey;

    setLoading(true); setError('');
    setMessages((prev) => [...prev, { role: 'user', content }]);
    try {
      const res = await apiFetch('/agent/chat/', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      setMessages((prev) => [...prev, {
        role: 'assistant',
        content: res.reply,
        tool_calls: res.tool_calls,
        warnings: res.warnings,
        provider: res.provider,
        is_fallback: res.is_fallback,
      }]);
    } catch (e) {
      setError(e.message);
      setMessages((prev) => [...prev, {
        role: 'assistant',
        content: '',
        error: e.message,
      }]);
    } finally {
      setLoading(false);
      setRetryKey('');
    }
  };

  const onSend = (e) => { e.preventDefault(); sendMessage(input); setInput(''); };

  const handleRetry = (content) => {
    setRetryKey('retry');
    sendMessage(content);
  };

  return (
    <div className="agent-page" role="main" aria-label={L.title}>
      <div className="panel">
        <div className="panel-head">
          <h3>{L.title}</h3>
          {selectedWarehouse && (
            <small className="muted">
              {L.warehouse}: {warehouses.find((w) => String(w.id) === String(selectedWarehouse))?.code || selectedWarehouse}
            </small>
          )}
        </div>

        <div className="agent-conversation" ref={listRef}>
          {messages.length === 0 && !loading && (
            <div className="empty">
              <h4>{L.emptyTitle}</h4>
              <p className="muted">{L.empty}</p>
            </div>
          )}
          {messages.map((msg, i) => (
            msg.role === 'user'
              ? <UserMessage key={i} content={msg.content} />
              : <AssistantMessage key={i} msg={msg} lang={lang} />
          ))}
          {messages.length === 0 && !loading && (
            <div className="actions" style={{ marginTop: 12 }}>
              {['What is the current stock?', 'Am I below reorder point?', 'Show me recent movements', 'Create a requisition for item X'].map((s, i) => (
                <button key={i} className="mini" onClick={() => sendMessage(s)}>{s}</button>
              ))}
              {selectedWarehouse && ['What is the stockout risk for my top items?', 'Show me cycle count priorities', 'Any inventory anomalies to review?'].map((s, i) => (
                <button key={i} className="mini" onClick={() => sendMessage(s)}>{s}</button>
              ))}
            </div>
          )}
          {loading && (
            <div className="assistant-msg">
              <div className="msg-content muted">{L.thinking}…</div>
            </div>
          )}
        </div>

        {error && !loading && messages.length === 0 && (
          <div className="alert danger" role="alert">
            {L.error}: {error}
            <button className="link-button" style={{ marginLeft: 8 }} onClick={() => handleRetry(input)}>
              {L.retry}
            </button>
          </div>
        )}

        {selectedWarehouse ? (
          <div className="muted small" style={{ marginBottom: 8 }}>
            {L.warehouse}: {warehouses.find((w) => String(w.id) === String(selectedWarehouse))?.code || selectedWarehouse}
            <button className="link-button" style={{ marginLeft: 8 }} onClick={() => setSelectedWarehouse('')}>{L.change}</button>
          </div>
        ) : (
          <div className="form-grid" style={{ gridTemplateColumns: '1fr auto', marginBottom: 0 }}>
            <select
              value={selectedWarehouse}
              onChange={(e) => setSelectedWarehouse(e.target.value)}
              aria-label={L.warehouse}
            >
              <option value="">{L.warehouse}…</option>
              {warehouses.map((w) => (
                <option key={w.id} value={w.id}>{w.code} · {w.name_en}</option>
              ))}
            </select>
          </div>
        )}

        <form className="actions" style={{ marginTop: 12 }} onSubmit={onSend}>
          <input
            className="wide"
            value={input}
            placeholder={L.placeholder}
            onChange={(e) => setInput(e.target.value)}
            disabled={loading}
            aria-label={L.placeholder}
            autoComplete="off"
          />
          <button
            className="primary"
            type="submit"
            disabled={loading || !input.trim()}
            aria-busy={loading}
          >
            {loading ? L.sending : L.send}
          </button>
        </form>
      </div>
    </div>
  );
}
