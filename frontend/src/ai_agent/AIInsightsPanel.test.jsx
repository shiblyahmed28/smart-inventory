import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { render, screen, waitFor, cleanup } from '@testing-library/react';
import AIInsightsPanel from './AIInsightsPanel';

afterEach(() => {
  vi.restoreAllMocks();
  cleanup();
});

const mockJobs = [
  { id: 1, job_type: 'STOCKOUT_SCAN', status: 'SUCCESS', last_run_at: '2026-10-04T01:00:00Z', next_run_at: '2026-10-04T02:00:00Z', run_count: 12, consecutive_failures: 0, last_error: '' },
  { id: 2, job_type: 'DAILY_BRIEF', status: 'FAILED', last_run_at: '2026-10-04T01:00:00Z', next_run_at: null, run_count: 5, consecutive_failures: 2, last_error: 'AI down' },
];

const mockMetrics = {
  total_jobs: 8,
  enabled_jobs: 6,
  total_runs: 450,
  total_failures: 12,
};

function setupFetchMock({ jobsResponse = mockJobs, metricsResponse = mockMetrics, error = null } = {}) {
  vi.spyOn(global, 'fetch').mockImplementation((url, opts) => {
    const path = new URL(url, 'http://localhost').pathname;

    if (path === '/api/agent/jobs/metrics/') {
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: () => Promise.resolve(metricsResponse),
      });
    }

    if (path === '/api/agent/jobs/' || path === '/api/agent/jobs') {
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: () => Promise.resolve(jobsResponse),
      });
    }

    if (path.match(/\/api\/agent\/jobs\/\d+\/(run|toggle)/)) {
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: () => Promise.resolve({ success: true }),
      });
    }

    return Promise.resolve({
      ok: false,
      status: 404,
      headers: { get: () => 'application/json' },
      json: () => Promise.resolve({ detail: error || 'Not found' }),
    });
  });
}

describe('AIInsightsPanel', () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('lang', 'en');
  });

  it('renders the panel title', async () => {
    setupFetchMock();
    render(<AIInsightsPanel />);
    expect(screen.getByText('AI Insights & Scheduled Jobs')).toBeInTheDocument();
  });

  it('fetches and displays jobs', async () => {
    setupFetchMock();
    render(<AIInsightsPanel />);
    await waitFor(() => {
      expect(screen.getByText('STOCKOUT_SCAN')).toBeInTheDocument();
    });
    expect(screen.getByText('DAILY_BRIEF')).toBeInTheDocument();
    expect(screen.getAllByText('Last Run:')).length > 0;
  });

  it('displays metrics', async () => {
    setupFetchMock();
    render(<AIInsightsPanel />);
    await waitFor(() => {
      expect(screen.getByText('Total Jobs')).toBeInTheDocument();
    });
    expect(screen.getAllByText('8')).length > 0;
  });

  it('shows failure count and error for failed jobs', async () => {
    setupFetchMock();
    render(<AIInsightsPanel />);
    await waitFor(() => {
      expect(screen.getByText('AI down')).toBeInTheDocument();
    });
  });

  it('displays empty state when no jobs', async () => {
    setupFetchMock({ jobsResponse: [] });
    render(<AIInsightsPanel />);
    await waitFor(() => {
      expect(screen.getByText(/No scheduled AI jobs configured/)).toBeInTheDocument();
    });
  });

  it('shows status pills for each job', async () => {
    setupFetchMock();
    render(<AIInsightsPanel />);
    await waitFor(() => {
      expect(screen.getByText('Success')).toBeInTheDocument();
    });
    expect(screen.getByText('Failed')).toBeInTheDocument();
  });

  it('handles API error gracefully', async () => {
    setupFetchMock({ error: 'Network error' });
    render(<AIInsightsPanel />);
    await waitFor(() => {
      expect(screen.queryByText('AI down')).not.toBeInTheDocument();
    });
  });

  it('renders Run Now and Toggle buttons for each job', async () => {
    setupFetchMock();
    render(<AIInsightsPanel />);
    await waitFor(() => {
      expect(screen.getAllByText('Run Now')).length >= 2;
    });
    expect(screen.getAllByText('Toggle').length).toBe(2);
  });

  it('uses Bengali translations when lang is bn', async () => {
    localStorage.setItem('lang', 'bn');
    setupFetchMock();
    render(<AIInsightsPanel />);
    await waitFor(() => {
      expect(screen.getByText('আইআই ইনসাইটস ও শিডিউল্ড জবস')).toBeInTheDocument();
    });
  });
});
