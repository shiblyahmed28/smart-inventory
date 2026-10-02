import React, { useEffect, useState } from 'react';

const API = '/api';

export default function AiProviderStatus() {
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API}/ai/provider/status/`, { credentials: 'include' });
      const contentType = res.headers.get('content-type') || '';
      const text = await res.text();
      if (!res.ok) {
        // Non-JSON error (e.g. login redirect / 404 HTML) should not crash the parse.
        const detail = contentType.includes('application/json')
          ? (text && JSON.parse(text)?.detail)
          : `HTTP ${res.status}`;
        throw new Error(detail || res.statusText);
      }
      if (!contentType.includes('application/json')) {
        throw new Error(`AI status unavailable (HTTP ${res.status})`);
      }
      setStatus(text ? JSON.parse(text) : {});
    } catch (e) {
      setError(e.message || 'Failed to load AI status');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (loading) return <div className="ai-status"><span className="ai-loading">Loading AI status…</span></div>;
  if (error) return <div className="ai-status ai-error"><span className="ai-error-text">Error: {error}</span></div>;
  if (!status) return <div className="ai-status"><span className="ai-empty">No AI status available.</span></div>;

  const badge = status.is_mock ? 'Mock (offline)' : status.provider;
  return (
    <div className="ai-status">
      <h3>AI Provider Status</h3>
      <div className="ai-row"><b>Provider:</b> {badge}</div>
      <div className="ai-row"><b>Model:</b> {status.model || '—'}</div>
      <div className="ai-row"><b>Mode:</b> {status.is_mock ? 'offline / CPU-first' : 'external'}</div>
      <div className="ai-row"><b>Enabled:</b> {status.ai_enabled ? 'Yes' : 'No (toggle in Master Settings)'}</div>
      <div className="ai-row"><b>Health:</b> {status.health ? (status.health.available ? 'available' : 'degraded') : '—'}</div>
    </div>
  );
}
