import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { BulkImportPage } from './BulkImportPage'

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status })
}

describe('BulkImportPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('disables Apply while the dry run reports any error row', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        if (String(url).includes('/import/')) {
          return jsonResponse({
            token: 'tok-1',
            rows: [{ row_number: 1, status: 'error', errors: { category_code: 'Unknown.' }, data: {} }],
            counts: { create: 0, update: 0, error: 1 },
          })
        }
        return jsonResponse({ detail: 'unexpected' }, 404)
      }),
    )

    render(<BulkImportPage />)

    const file = new File(['sku,name_en\n,Widget'], 'items.csv', { type: 'text/csv' })
    const input = screen.getByLabelText(/file|ফাইল/i) as HTMLInputElement
    fireEvent.change(input, { target: { files: [file] } })

    fireEvent.click(screen.getByRole('button', { name: /dry run|ড্রাই রান/i }))

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /apply|প্রয়োগ/i })).toBeDisabled()
    })
  })

  it('enables Apply when the dry run has no errors', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        if (String(url).includes('/import/')) {
          return jsonResponse({
            token: 'tok-2',
            rows: [{ row_number: 1, status: 'create', errors: {}, data: {} }],
            counts: { create: 1, update: 0, error: 0 },
          })
        }
        return jsonResponse({ detail: 'unexpected' }, 404)
      }),
    )

    render(<BulkImportPage />)

    const file = new File(['sku,name_en\n,Widget'], 'items.csv', { type: 'text/csv' })
    const input = screen.getByLabelText(/file|ফাইল/i) as HTMLInputElement
    fireEvent.change(input, { target: { files: [file] } })

    fireEvent.click(screen.getByRole('button', { name: /dry run|ড্রাই রান/i }))

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /apply|প্রয়োগ/i })).toBeEnabled()
    })
  })
})
