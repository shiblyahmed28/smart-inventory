import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import AiProviderStatus from './AiProviderStatus';

afterEach(() => {
  vi.restoreAllMocks();
});

function mockFetch(response, options = {}) {
  return vi.spyOn(global, 'fetch').mockResolvedValue({
    ok: true,
    status: 200,
    statusText: 'OK',
    headers: { get: () => 'application/json' },
    json: () => Promise.resolve(response),
    text: () => Promise.resolve(JSON.stringify(response)),
    ...options,
  });
}

describe('AiProviderStatus component', () => {
  it('shows a loading state initially', async () => {
    const controller = new AbortController();
    mockFetch({}, { signal: controller.signal });
    const { container } = render(<AiProviderStatus />);
    expect(container.textContent).toContain('Loading AI status');
  });

  it('renders provider, model and enabled state when loaded', async () => {
    mockFetch({ provider: 'MockAIProvider', model: 'mock-simple', is_mock: true,
                ai_enabled: true, health: { available: true } });
    render(<AiProviderStatus />);
    await waitFor(() => expect(screen.getByText('AI Provider Status')).toBeTruthy());
    expect(screen.getByText(/Mock/)).toBeTruthy();
    expect(screen.getByText(/mock-simple/)).toBeTruthy();
    expect(screen.getByText(/Yes/)).toBeTruthy();
    expect(screen.getByText(/available/)).toBeTruthy();
  });

  it('shows disabled message when ai_enabled is false', async () => {
    mockFetch({ provider: 'MockAIProvider', model: 'mock-simple', is_mock: true,
                ai_enabled: false, health: { available: true } });
    render(<AiProviderStatus />);
    await waitFor(() => expect(screen.getByText('AI Provider Status')).toBeTruthy());
    expect(screen.getByText(/No.*Master Settings/)).toBeTruthy();
  });

  it('renders an error state when the request fails', async () => {
    vi.spyOn(global, 'fetch').mockRejectedValue(new Error('Network down'));
    render(<AiProviderStatus />);
    await waitFor(() => expect(screen.getByText(/Error:/)).toBeTruthy());
    expect(screen.getByText(/Network down/)).toBeTruthy();
  });
});
