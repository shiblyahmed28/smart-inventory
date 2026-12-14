import React, { useEffect, useRef, useState } from 'react';

const API = '/api';

async function apiFetch(path, opts = {}) {
  const method = (opts.method || 'GET').toUpperCase();
  const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
  let res = await fetch(`${API}${path}`, { ...opts, credentials: 'include', headers });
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
    title: 'AI Insights & Scheduled Jobs',
    empty: 'No scheduled AI jobs configured yet.',
    jobType: 'Job Type',
    status: 'Status',
    lastRun: 'Last Run',
    nextRun: 'Next Run',
    runCount: 'Runs',
    failures: 'Failures',
    enabled: 'Enabled',
    actions: 'Actions',
    runNow: 'Run Now',
    toggle: 'Toggle',
    metrics: 'Metrics',
    totalJobs: 'Total Jobs',
    enabledJobs: 'Enabled',
    totalRuns: 'Total Runs',
    totalFailures: 'Total Failures',
    avgDuration: 'Avg Duration (ms)',
    pending: 'Pending',
    running: 'Running',
    success: 'Success',
    failed: 'Failed',
    timeout: 'Timeout',
    schedule: 'Schedule',
    loading: 'Loading…',
    refresh: 'Refresh',
    insights: 'Insights',
    viewDetails: 'View Details',
    riskHigh: 'High Risk',
    riskMedium: 'Medium Risk',
  },
  bn: {
    title: 'আইআই ইনসাইটস ও শিডিউল্ড জবস',
    empty: 'কোনো শিডিউল করা আইআই জব কনফিগার করা হয়নি।',
    jobType: 'জব টাইপ',
    status: 'স্ট্যাটাস',
    lastRun: 'শেষ রান',
    nextRun: 'পরবর্তী রান',
    runCount: 'রানস',
    failures: 'ব্যর্থতা',
    enabled: 'এনাবল',
    actions: 'একশনস',
    runNow: 'এখনই রান',
    toggle: 'টগল',
    metrics: 'মেট্রিক্স',
    totalJobs: 'মোট জবস',
    enabledJobs: 'এনাবলড',
    totalRuns: 'মোট রানস',
    totalFailures: 'মোট ব্যর্থতা',
    avgDuration: 'গড় সময় (ms)',
    pending: 'পেন্ডিং',
    running: 'রানিং',
    success: 'সাক্সেস',
    failed: 'ব্যর্টা',
    timeout: 'টাইমআউট',
    schedule: 'স্কিউয়েজ',
    loading: 'লোডিং…',
    refresh: 'রিফ্রেশ',
    insights: 'ইনসাইটস',
    viewDetails: 'ডিটেলস দেখুন',
    riskHigh: 'হাই রিস্ক',
    riskMedium: 'মিডিয়াম রিস্ক',
  },
};

const STATUS_COLORS = {
  PENDING: { bg: '#f0f1ff', fg: '#3730a3' },
  RUNNING: { bg: '#fff5f0', fg: '#9a2a00' },
  SUCCESS: { bg: '#f0fdf4', fg: '#15803d' },
  FAILED: { bg: '#ffe7eb', fg: '#8b2030' },
  TIMEOUT: { bg: '#fffbeb', fg: '#92400e' },
  CANCELLED: { bg: '#f1f1f1', fg: '#6b7280' },
};

function StatusPill({ status, lang }) {
  const L = LABELS[lang] || LABELS.en;
  const c = STATUS_COLORS[status] || STATUS_COLORS.PENDING;
  const text = L[status.toLowerCase()] || status;
  return <span className="status" style={{ background: c.bg, color: c.fg }}>{text}</span>;
}

function JobCard({ job, lang, onAction }) {
  const L = LABELS[lang] || LABELS.en;
  const lastRun = job.last_run_at ? new Date(job.last_run_at).toLocaleString() : L.pending;

  return (
    <div className="tool-call-card">
      <div className="tool-call-header">
        <strong>{job.job_type}</strong>
        <StatusPill status={job.status} lang={lang} />
      </div>
      <div className="field"><small className="muted">{L.lastRun}:</small> {lastRun}</div>
      <div className="field"><small className="muted">{L.nextRun}:</small> {job.next_run_at ? new Date(job.next_run_at).toLocaleString() : '—'}</div>
      <div className="field"><small className="muted">{L.runCount}:</small> {job.run_count}</div>
      <div className="field"><small className="muted">{L.failures}:</small> {job.consecutive_failures}</div>
      {job.last_error && (
        <div className="alert danger small">{job.last_error}</div>
      )}
      <div className="actions">
        <button className="mini" onClick={() => onAction(job, 'run')}>{L.runNow}</button>
        <button className="mini" onClick={() => onAction(job, 'toggle')}>{L.toggle}</button>
      </div>
    </div>
  );
}

export default function AIInsightsPanel() {
  const lang = localStorage.getItem('lang') || 'en';
  const L = LABELS[lang] || LABELS.en;
  const [jobs, setJobs] = useState([]);
  const [metrics, setMetrics] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleAction = async (job, action) => {
    try {
      await apiFetch(`/agent/jobs/${job.id}/${action}/`, { method: 'POST' });
      fetchJobs();
    } catch (e) {
      setError(e.message);
    }
  };

  const fetchJobs = async () => {
    setLoading(true);
    setError('');
    try {
      const [jobsData, metricsData] = await Promise.all([
        apiFetch('/agent/jobs/'),
        apiFetch('/agent/jobs/metrics/'),
      ]);
      setJobs(jobsData);
      setMetrics(metricsData);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchJobs(); }, []);

  return (
    <div className="agent-page" role="main" aria-label={L.title}>
      <div className="panel">
        <div className="panel-head">
          <h3>{L.title}</h3>
          <button className="mini" onClick={fetchJobs} disabled={loading}>{L.refresh}</button>
        </div>
        {metrics.total_jobs !== undefined && (
          <div className="grid" style={{ gridTemplateColumns: 'repeat(4, 1fr)', gap: 12, marginBottom: 16 }}>
            <div className="field"><small className="muted">{L.totalJobs}</small> <strong>{metrics.total_jobs}</strong></div>
            <div className="field"><small className="muted">{L.enabledJobs}</small> <strong>{metrics.enabled_jobs}</strong></div>
            <div className="field"><small className="muted">{L.totalRuns}</small> <strong>{metrics.total_runs}</strong></div>
            <div className="field"><small className="muted">{L.totalFailures}</small> <strong>{metrics.total_failures}</strong></div>
          </div>
        )}
        {error && <div className="alert danger" role="alert">{L.loading}: {error}</div>}
        {jobs.length === 0 && !loading && (
          <div className="empty"><p className="muted">{L.empty}</p></div>
        )}
        {!loading && jobs.map((job) => (
          <JobCard key={job.id} job={job} lang={lang} onAction={handleAction} />
        ))}
        {loading && <div className="muted">{L.loading}</div>}
      </div>
    </div>
  );
}
