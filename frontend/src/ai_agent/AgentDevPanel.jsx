import React, { useEffect, useState } from 'react';

const API = '/api';

function getCookie(name) {
  const m = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
  return m ? decodeURIComponent(m[2]) : '';
}

function getCSRF() {
  return getCookie('csrftoken');
}

async function ensureCSRF() {
  if (!document.cookie.includes('csrftoken=')) {
    await fetch(`${API}/auth/csrf/`, { credentials: 'include' });
  }
}

async function apiFetch(path, opts = {}) {
  const method = (opts.method || 'GET').toUpperCase();
  const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const token = getCSRF();
    if (token) headers['X-CSRFToken'] = token;
  }
  let res = await fetch(`${API}${path}`, { ...opts, credentials: 'include', headers });
  if (res.status === 403 && !headers['X-CSRFToken']) {
    await ensureCSRF();
    res = await fetch(`${API}${path}`, { ...opts, credentials: 'include',
      headers: { ...headers, 'X-CSRFToken': getCSRF() } });
  }
  const content = res.headers.get('content-type') || '';
  const body = content.includes('application/json') ? await res.json().catch(() => ({})) : await res.text();
  if (!res.ok) {
    throw new Error(body?.detail || (typeof body === 'string' ? body : res.statusText));
  }
  return body;
}

export default function AgentDevPanel() {
  const [message, setMessage] = useState('');
  const [conversation, setConversation] = useState([]);
  const [isSending, setIsSending] = useState(false);
  const [tools, setTools] = useState([]);
  const [error, setError] = useState(null);

  const loadTools = async () => {
    try {
      const data = await apiFetch('/agent/tools/');
      if (Array.isArray(data)) setTools(data);
      else if (data.tools) setTools(data.tools);
    } catch (e) {
      setError(String(e.message || e));
    }
  };

  useEffect(() => { loadTools(); }, []);

  const sendMessage = async () => {
    if (!message.trim() || isSending) return;
    setIsSending(true);
    setError(null);
    const userTurn = { role: 'user', content: message };
    setConversation(prev => [...prev, userTurn]);
    try {
      const data = await apiFetch('/agent/chat/', {
        method: 'POST',
        body: JSON.stringify({ message }),
      });
      if (data.reply) {
        setConversation(prev => [...prev, { role: 'assistant', content: data.reply }]);
      }
      if (data.warnings && data.warnings.length) {
        setError(data.warnings.join(', '));
      }
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setIsSending(false);
      setMessage('');
    }
  };

  return (
    <div className="agent-panel">
      <h3>Agent Dev Panel</h3>
      <div className="agent-tools">
        <small>Available tools: {tools.length}</small>
        <ul>
          {tools.map(t => <li key={t.name}>{t.name} ({t.operation_type})</li>)}
        </ul>
      </div>
      <div className="agent-conversation">
        {conversation.map((turn, i) => (
          <div key={i} className={`agent-turn agent-${turn.role}`}>
            <b>{turn.role}:</b> {turn.content}
          </div>
        ))}
      </div>
      {error && <div className="agent-error">{error}</div>}
      <div className="agent-input">
        <input
          type="text"
          value={message}
          placeholder="Ask about stock, items, forecasts..."
          onChange={e => setMessage(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && sendMessage()}
          disabled={isSending}
        />
        <button onClick={sendMessage} disabled={isSending || !message.trim()}>
          {isSending ? 'Sending…' : 'Send'}
        </button>
      </div>
    </div>
  );
}
