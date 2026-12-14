import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import AgentDevPanel from './AgentDevPanel';

afterEach(() => {
  vi.restoreAllMocks();
});

function mockFetch(jsonResponse, initResponse = true) {
  return vi.spyOn(global, 'fetch').mockImplementation((url, opts) => {
    if (url.endsWith('/agent/tools/')) {
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: () => Promise.resolve(initResponse ? { tools: jsonResponse } : jsonResponse),
        text: () => Promise.resolve(JSON.stringify(jsonResponse)),
      });
    }
    if (url.endsWith('/agent/chat/') && opts && opts.method === 'POST') {
      return Promise.resolve({
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: () => Promise.resolve(jsonResponse),
        text: () => Promise.resolve(JSON.stringify(jsonResponse)),
      });
    }
    return Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) });
  });
}

describe('AgentDevPanel component', () => {
  it('renders the panel header', () => {
    mockFetch([]);
    const { container } = render(<AgentDevPanel />);
    expect(container.textContent).toContain('Agent Dev Panel');
  });

  it('loads and displays available tools', async () => {
    mockFetch([
      { name: 'get_current_stock', operation_type: 'READ' },
      { name: 'search_items', operation_type: 'READ' },
    ]);
    render(<AgentDevPanel />);
    await waitFor(() => {
      expect(screen.getByText(/Available tools: 2/)).toBeTruthy();
    });
    expect(screen.getByText(/get_current_stock/)).toBeTruthy();
    expect(screen.getByText(/search_items/)).toBeTruthy();
  });

  it('sends a message and shows the assistant reply', async () => {
    mockFetch([
      { name: 'get_current_stock', operation_type: 'READ' },
    ]);
    render(<AgentDevPanel />);
    await waitFor(() => expect(screen.getByText(/Available tools: 1/)).toBeTruthy());
    const input = screen.getByPlaceholderText('Ask about stock, items, forecasts...');
    fireEvent.change(input, { target: { value: 'What is the stock of ITEM-001?' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => {
      const turns = screen.getAllByText(/user:|assistant:/);
      expect(turns.length).toBeGreaterThan(0);
    });
  });

  it('disables the send button while sending', async () => {
    mockFetch([
      { name: 'get_current_stock', operation_type: 'READ' },
    ]);
    render(<AgentDevPanel />);
    await waitFor(() => expect(screen.getByText(/Available tools: 1/)).toBeTruthy());
    const input = screen.getByPlaceholderText('Ask about stock, items, forecasts...');
    fireEvent.change(input, { target: { value: 'hello' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => {
      expect(screen.queryByText('Sending…')).toBeTruthy();
    });
    await waitFor(() => {
      expect(screen.queryByText('Sending…')).toBeFalsy();
    });
  });
});
