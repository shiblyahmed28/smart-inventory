import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import AiCopilot from './AiCopilot';

afterEach(() => { vi.restoreAllMocks(); });

const jsonResp = (data, ok = true, status = 200) => ({
  ok, status, statusText: ok ? 'OK' : 'Error',
  headers: { get: () => 'application/json' },
  json: () => Promise.resolve(data),
  text: () => Promise.resolve(JSON.stringify(data)),
});

function routeFetch(handlers) {
  return vi.spyOn(global, 'fetch').mockImplementation((input) => {
    const url = typeof input === 'string' ? input : (input?.url || '');
    const key = Object.keys(handlers).find((k) => url.includes(k));
    return Promise.resolve(handlers[key] ? handlers[key]() : jsonResp({}));
  });
}

describe('AiCopilot component', () => {
  it('renders an empty state with suggestions before talking', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true, health: { available: true } }),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText(/AI Copilot/)).toBeTruthy());
    expect(screen.getByText(/No questions yet/)).toBeTruthy();
    expect(screen.getByText(/What is the stock here\?/)).toBeTruthy();
  });

  it('disables the send button until a warehouse is selected', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('AI Copilot')).toBeTruthy());
    expect(screen.getByText('Send')).toBeDisabled();
  });

  it('posts a question and renders the labeled assistant reply', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
      '/ai/chat/': () => jsonResp({
        reply: 'In Warehouse 1, AI2-001 has 100 units available.',
        label: 'FACT', is_fallback: false,
        tool_calls: [{ name: 'get_current_stock', arguments: {} }],
        scope: { organization: 'org-1', warehouse: 'w1' },
      }),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('WH1 · Warehouse 1')).toBeTruthy());
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'w1' } });
    fireEvent.change(screen.getByPlaceholderText(/Ask a question/i), { target: { value: 'what is the stock' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText(/In Warehouse 1/)).toBeTruthy());
    expect(screen.getByText('FACT')).toBeTruthy();
  });

  it('renders a CALCULATION label badge for valuation answers', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
      '/ai/chat/': () => jsonResp({
        reply: 'Total book value of stock in Warehouse 1 is 1000.',
        label: 'CALCULATION', is_fallback: false,
        tool_calls: [{ name: 'get_stock_valuation', arguments: {} }],
        scope: { organization: 'org-1', warehouse: 'w1' },
      }),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('WH1 · Warehouse 1')).toBeTruthy());
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'w1' } });
    fireEvent.change(screen.getByPlaceholderText(/Ask a question/i), { target: { value: 'value' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText('CALCULATION')).toBeTruthy());
  });

  it('renders a CALCULATION label badge for the forecast dashboard', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
      '/ai/chat/': () => jsonResp({
        reply: 'Forecast dashboard for Warehouse 1: 1 item(s), 1 at high stockout risk.',
        label: 'CALCULATION', is_fallback: false,
        tool_calls: [{ name: 'forecast_dashboard', arguments: {} }],
        scope: { organization: 'org-1', warehouse: 'w1' },
      }),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('WH1 · Warehouse 1')).toBeTruthy());
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'w1' } });
    fireEvent.change(screen.getByPlaceholderText(/Ask a question/i), { target: { value: 'forecast dashboard' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText('CALCULATION')).toBeTruthy());
  });

  it('renders a restock requisition handoff as a SUMMARY', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
      '/ai/chat/': () => jsonResp({
        reply: 'Prepared a restock requisition handoff for Warehouse 1: POST /requisitions/ ...',
        label: 'SUMMARY', is_fallback: false,
        tool_calls: [{ name: 'create_requisition_handoff', arguments: { item_id: 'i1', quantity: 50 } }],
        scope: { organization: 'org-1', warehouse: 'w1' },
      }),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('WH1 · Warehouse 1')).toBeTruthy());
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'w1' } });
    fireEvent.change(screen.getByPlaceholderText(/Ask a question/i), { target: { value: 'restock item i1' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText('SUMMARY')).toBeTruthy());
  });

  it('renders an error state when the chat request fails', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
      '/ai/chat/': () => jsonResp({ detail: 'AI is disabled.' }, false, 503),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('WH1 · Warehouse 1')).toBeTruthy());
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'w1' } });
    fireEvent.change(screen.getByPlaceholderText(/Ask a question/i), { target: { value: 'stock' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText(/Error:/)).toBeTruthy());
    expect(screen.getByText(/AI is disabled/)).toBeTruthy();
  });

  it('renders a CALCULATION badge for anomaly scan results', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
      '/ai/chat/': () => jsonResp({
        reply: 'Anomaly scan for Warehouse 1: 1 overstock, 0 understock item(s).',
        label: 'CALCULATION', is_fallback: false,
        tool_calls: [{ name: 'get_anomalies', arguments: {} }],
        scope: { organization: 'org-1', warehouse: 'w1' },
      }),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('WH1 · Warehouse 1')).toBeTruthy());
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'w1' } });
    fireEvent.change(screen.getByPlaceholderText(/Ask a question/i), { target: { value: 'show me anomalies' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText('CALCULATION')).toBeTruthy());
  });

  it('renders a rate-limit error message and keeps the conversation', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
      '/ai/chat/': () => jsonResp({ detail: 'Rate limit exceeded. Please wait and try again.' }, false, 429),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('WH1 · Warehouse 1')).toBeTruthy());
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'w1' } });
    fireEvent.change(screen.getByPlaceholderText(/Ask a question/i), { target: { value: 'stock' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText(/Rate limit exceeded/)).toBeTruthy());
  });

  it('renders a SUMMARY badge for a document intake draft', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
      '/ai/chat/': () => jsonResp({
        reply: 'Created draft document INVOICE#… in Warehouse 1: 2 line item(s), confidence 0.8.',
        label: 'SUMMARY', is_fallback: false,
        tool_calls: [{ name: 'intake_document', arguments: { doc_type: 'INVOICE', content: '...' } }],
        scope: { organization: 'org-1', warehouse: 'w1' },
      }),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('WH1 · Warehouse 1')).toBeTruthy());
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'w1' } });
    fireEvent.change(screen.getByPlaceholderText(/Ask a question/i), { target: { value: 'scan invoice' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText('SUMMARY')).toBeTruthy());
  });

  it('renders a CALCULATION badge for supplier performance results', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
      '/ai/chat/': () => jsonResp({
        reply: 'Supplier performance for Warehouse 1: 1 supplier(s), 1 insight(s).',
        label: 'CALCULATION', is_fallback: false,
        tool_calls: [{ name: 'get_supplier_performance', arguments: {} }],
        scope: { organization: 'org-1', warehouse: 'w1' },
      }),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('WH1 · Warehouse 1')).toBeTruthy());
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'w1' } });
    fireEvent.change(screen.getByPlaceholderText(/Ask a question/i), { target: { value: 'supplier performance' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText('CALCULATION')).toBeTruthy());
  });

  it('renders a CALCULATION badge for redistribution plan results', async () => {
    routeFetch({
      '/warehouses/': () => jsonResp([{ id: 'w1', code: 'WH1', name_en: 'Warehouse 1' }]),
      '/ai/provider/status/': () => jsonResp({ provider: 'mock', is_mock: true, ai_enabled: true }),
      '/ai/chat/': () => jsonResp({
        reply: 'Redistribution plan for Warehouse 1: 1 transfer(s), 1 shortage warehouse(s).',
        label: 'CALCULATION', is_fallback: false,
        tool_calls: [{ name: 'get_redistribution_plan', arguments: {} }],
        scope: { organization: 'org-1', warehouse: 'w1' },
      }),
    });
    render(<AiCopilot />);
    await waitFor(() => expect(screen.getByText('WH1 · Warehouse 1')).toBeTruthy());
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'w1' } });
    fireEvent.change(screen.getByPlaceholderText(/Ask a question/i), { target: { value: 'redistribute stock between warehouses' } });
    fireEvent.click(screen.getByText('Send'));
    await waitFor(() => expect(screen.getByText('CALCULATION')).toBeTruthy());
  });
});
