import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { CategoryTreePage } from './CategoryTreePage'

const CATEGORIES = [
  { id: 1, parent: null, code: 'ELEC', name_i18n: { en: 'Electrical' }, name: 'Electrical', is_active: true, path: 'ELEC' },
  { id: 2, parent: 1, code: 'CABLE', name_i18n: { en: 'Cable' }, name: 'Cable', is_active: true, path: 'ELEC/CABLE' },
]

describe('CategoryTreePage', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify(CATEGORIES), { status: 200 })),
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('nests a child category under its parent', async () => {
    render(<CategoryTreePage />)

    await waitFor(() => {
      expect(screen.getByText('Electrical')).toBeInTheDocument()
    })

    // Collapsed by default — expand it to reveal the child.
    fireEvent.click(screen.getByRole('button', { name: /expand|collapse|প্রসারিত/i }))

    // The child is rendered inside a .tree-children block, proving the flat
    // list from the API was actually assembled into a tree, not just listed.
    const child = screen.getByText('Cable')
    expect(child.closest('.tree-children')).not.toBeNull()
  })
})
