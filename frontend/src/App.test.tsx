import { render, screen, waitFor } from '@testing-library/react'
import { BrowserRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'

describe('App', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        if (String(url).includes('/api/auth/csrf/')) {
          return new Response(JSON.stringify({ detail: 'ok' }), { status: 200 })
        }
        // /api/auth/me/ — unauthenticated
        return new Response(JSON.stringify({ detail: 'not authenticated' }), { status: 401 })
      }),
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('shows the login page when there is no active session', async () => {
    render(
      <BrowserRouter>
        <App />
      </BrowserRouter>,
    )

    await waitFor(() => {
      expect(screen.getByLabelText(/username or email|ইউজারনেম বা ইমেইল/i)).toBeInTheDocument()
    })
  })
})
