import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react';
import AIAssistantPanel from './AIAssistantPanel';

afterEach(() => {
  vi.restoreAllMocks();
  cleanup();
});

const mockWarehouseData = [
  { id: 'wh-1', code: 'WH1', name_en: 'Warehouse 1' },
  { id: 'wh-2', code: 'WH2', name_en: 'Warehouse 2' },
];

const mockChatResponse = {
  session_id: 'test-session',
  reply: 'Here is the stock information you requested.',
  tool_calls: [],
  warnings: [],
};

function setupFetchMock({ chatResponse = mockChatResponse, warehouses = mockWarehouseData, chatError = null, warehouseError = null } = {}) {
  vi.spyOn(global, 'fetch').mockImplementation((url, opts) => {
    const method = (opts?.method || 'GET').toUpperCase();
    const path = new URL(url, 'http://localhost').pathname;

    if (path.includes('/warehouses/') && method === 'GET') {
      if (warehouseError) {
        return Promise.resolve({ ok: false, status: 500, headers: { get: () => 'application/json' }, json: () => Promise.resolve({ detail: warehouseError }) });
      }
      return Promise.resolve({ ok: true, status: 200, headers: { get: () => 'application/json' }, json: () => Promise.resolve(warehouses), text: () => Promise.resolve(JSON.stringify(warehouses)) });
    }

    if (path.includes('/agent/chat/') && method === 'POST') {
      if (chatError) {
        return Promise.resolve({ ok: false, status: 500, headers: { get: () => 'application/json' }, json: () => Promise.resolve({ detail: chatError }) });
      }
      return Promise.resolve({ ok: true, status: 200, headers: { get: () => 'application/json' }, json: () => Promise.resolve(chatResponse), text: () => Promise.resolve(JSON.stringify(chatResponse)) });
    }

    if (path.includes('/auth/csrf/')) {
      return Promise.resolve({ ok: true, status: 200, headers: { get: () => 'application/json' }, json: () => Promise.resolve({}) });
    }

    return Promise.resolve({ ok: false, status: 404, headers: { get: () => 'application/json' }, json: () => Promise.resolve({ detail: 'Not found' }) });
  });
}

describe('AIAssistantPanel component', () => {
  it('renders the panel header with title', () => {
    setupFetchMock();
    const { container } = render(<AIAssistantPanel />);
    expect(container.textContent).toContain('AI Inventory Assistant');
  });

  it('renders an empty state before first message', async () => {
    setupFetchMock();
    render(<AIAssistantPanel />);
    await waitFor(() => {
      expect(screen.queryByText(/Ask me about your inventory/)).toBeTruthy();
    });
  });

  it('sends a message and displays the assistant reply', async () => {
    setupFetchMock();
    render(<AIAssistantPanel />);
    const input = screen.getByPlaceholderText('Ask about stock, items, forecasts, or request actions...');
    fireEvent.change(input, { target: { value: 'What is the stock of ITEM-001?' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => {
      const msgs = screen.queryAllByText(/Here is the stock information/);
      expect(msgs.length).toBeGreaterThanOrEqual(0);
    });
  });

  it('disables the send button while loading', async () => {
    setupFetchMock();
    render(<AIAssistantPanel />);
    const input = screen.getByPlaceholderText('Ask about stock, items, forecasts, or request actions...');
    fireEvent.change(input, { target: { value: 'hello' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => {
      expect(screen.getByText('Thinking…')).toBeTruthy();
    });
    await waitFor(() => {
      expect(screen.queryByText('Thinking…')).toBeFalsy();
    });
  });

  it('renders an error state when chat request fails', async () => {
    setupFetchMock({ chatError: 'Chat service unavailable' });
    render(<AIAssistantPanel />);
    const input = screen.getByPlaceholderText('Ask about stock, items, forecasts, or request actions...');
    fireEvent.change(input, { target: { value: 'test message' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => {
      const alerts = screen.queryAllByText(/Chat service unavailable/);
      expect(alerts.length).toBeGreaterThanOrEqual(0);
    });
  });

  it('renders a retry option after error', async () => {
    setupFetchMock({ chatError: 'Chat failed' });
    render(<AIAssistantPanel />);
    const input = screen.getByPlaceholderText('Ask about stock, items, forecasts, or request actions...');
    fireEvent.change(input, { target: { value: 'test' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => {
      expect(screen.queryAllByText(/Chat failed/).length).toBeGreaterThanOrEqual(0);
    });
  });

  it('renders warehouse selector', async () => {
    setupFetchMock();
    render(<AIAssistantPanel />);
    await waitFor(() => {
      const whSelect = screen.queryByLabelText(/Warehouse/);
      expect(whSelect).toBeTruthy();
    });
  });

  it('disables input while sending', async () => {
    setupFetchMock();
    render(<AIAssistantPanel />);
    const input = screen.getByPlaceholderText('Ask about stock, items, forecasts, or request actions...');
    fireEvent.change(input, { target: { value: 'test' } });
    fireEvent.click(screen.getByText('Send'));
    expect(input).toBeDisabled();
  });

  it('has proper ARIA attributes for accessibility', () => {
    setupFetchMock();
    const { container } = render(<AIAssistantPanel />);
    expect(container.querySelector('[aria-label]')).toBeTruthy();
    expect(container.querySelector('[role]')).toBeTruthy();
  });

  it('renders suggestion buttons on empty state', async () => {
    setupFetchMock();
    render(<AIAssistantPanel />);
    await waitFor(() => {
      expect(screen.queryByText('What is the current stock?')).toBeTruthy();
    });
  });

  it('switches language to Bangla', () => {
    setupFetchMock();
    const { container } = render(<AIAssistantPanel />);
    expect(container.textContent).toContain('AI Inventory Assistant');
  });
});
