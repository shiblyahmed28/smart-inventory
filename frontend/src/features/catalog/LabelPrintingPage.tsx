import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router-dom'
import type { Item, LabelTemplate } from '../../api/catalog'
import { labelPreviewUrl, listItems, listLabelTemplates, printLabelSheet, resolveIdentifier } from '../../api/catalog'

interface LineItem {
  item: Item
  copies: number
}

export function LabelPrintingPage() {
  const { t, i18n } = useTranslation()
  const location = useLocation()

  const [templates, setTemplates] = useState<LabelTemplate[]>([])
  const [templateId, setTemplateId] = useState<number | ''>('')
  const [lines, setLines] = useState<LineItem[]>([])
  const [startOffset, setStartOffset] = useState(0)
  const [search, setSearch] = useState('')
  const [searchResults, setSearchResults] = useState<Item[]>([])
  const [scanValue, setScanValue] = useState('')
  const [scanError, setScanError] = useState<string | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [printing, setPrinting] = useState(false)

  useEffect(() => {
    void listLabelTemplates().then((loaded) => {
      setTemplates(loaded)
      if (loaded.length > 0) setTemplateId(loaded[0].id)
    })
  }, [])

  useEffect(() => {
    const preselected = (location.state as { itemIds?: number[] } | null)?.itemIds
    if (preselected && preselected.length > 0) {
      void listItems().then((all) => {
        const chosen = all.filter((i) => preselected.includes(i.id))
        setLines(chosen.map((item) => ({ item, copies: 1 })))
      })
    }
  }, [location.state])

  useEffect(() => {
    if (!search) {
      setSearchResults([])
      return
    }
    const handle = setTimeout(() => {
      void listItems({ search }).then(setSearchResults)
    }, 250)
    return () => clearTimeout(handle)
  }, [search])

  useEffect(() => {
    if (templateId === '' || lines.length === 0) {
      setPreviewUrl(null)
      return
    }
    const handle = setTimeout(() => {
      setPreviewUrl(
        labelPreviewUrl(
          templateId,
          lines.map((l) => ({ item_id: l.item.id, copies: l.copies })),
          startOffset,
        ),
      )
    }, 400)
    return () => clearTimeout(handle)
    // i18n.language: the label text is rendered server-side from the
    // current UI language, so a language toggle must refresh the preview
    // even though template/lines/startOffset haven't changed.
  }, [templateId, lines, startOffset, i18n.language])

  const template = templates.find((tpl) => tpl.id === templateId) ?? null

  function addItem(item: Item) {
    setLines((prev) => {
      if (prev.some((l) => l.item.id === item.id)) return prev
      return [...prev, { item, copies: 1 }]
    })
    setSearch('')
    setSearchResults([])
  }

  async function handleScan(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key !== 'Enter' || !scanValue.trim()) return
    setScanError(null)
    try {
      const item = await resolveIdentifier(scanValue.trim())
      addItem(item)
      setScanValue('')
    } catch {
      setScanError(t('catalog.labels.scanNotFound'))
    }
  }

  function setCopies(itemId: number, copies: number) {
    setLines((prev) => prev.map((l) => (l.item.id === itemId ? { ...l, copies: Math.max(1, copies) } : l)))
  }

  function removeLine(itemId: number) {
    setLines((prev) => prev.filter((l) => l.item.id !== itemId))
  }

  async function handlePrint() {
    if (templateId === '') return
    setPrinting(true)
    try {
      const blob = await printLabelSheet({
        template_id: templateId,
        items: lines.map((l) => ({ item_id: l.item.id, copies: l.copies })),
        start_offset: startOffset,
      })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = 'labels.pdf'
      link.click()
      URL.revokeObjectURL(url)
    } finally {
      setPrinting(false)
    }
  }

  const totalLabels = lines.reduce((sum, l) => sum + l.copies, 0)
  const gridCells = template ? template.columns * template.rows : 0

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('catalog.labels.title')}</h1>
          <p>{t('catalog.labels.subtitle')}</p>
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        <div className="card">
          <div className="card-head"><h2>{t('catalog.labels.pickTemplate')}</h2></div>
          <div className="card-body">
            <div className="field">
              <label htmlFor="label-template">{t('catalog.labels.pickTemplate')}</label>
              <select
                id="label-template"
                value={templateId}
                onChange={(e) => {
                  setTemplateId(Number(e.target.value))
                  setStartOffset(0)
                }}
              >
                {templates.map((tpl) => (
                  <option key={tpl.id} value={tpl.id}>{tpl.name}</option>
                ))}
              </select>
            </div>

            <div className="field">
              <label htmlFor="label-search">{t('catalog.labels.addItems')}</label>
              <input
                id="label-search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={t('catalog.items.searchPlaceholder')}
              />
              {searchResults.length > 0 && (
                <div className="card" style={{ marginTop: 6, marginBottom: 0 }}>
                  {searchResults.map((item) => (
                    <div
                      key={item.id}
                      className="tree-row"
                      style={{ cursor: 'pointer' }}
                      onClick={() => addItem(item)}
                    >
                      <span className="tree-name">{item.name} <span className="tree-code">{item.sku}</span></span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="field">
              <label htmlFor="label-scan">{t('catalog.labels.scanBarcode')}</label>
              <input
                id="label-scan"
                value={scanValue}
                onChange={(e) => setScanValue(e.target.value)}
                onKeyDown={(e) => void handleScan(e)}
                placeholder={t('catalog.labels.scanPlaceholder')}
              />
              {scanError && <span className="field-error">{scanError}</span>}
            </div>

            <div className="tbl-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t('catalog.items.sku')}</th>
                    <th>{t('catalog.items.name')}</th>
                    <th className="r">{t('catalog.labels.copies')}</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {lines.map((line) => (
                    <tr key={line.item.id}>
                      <td className="cell-mono">{line.item.sku}</td>
                      <td>{line.item.name}</td>
                      <td className="cell-num">
                        <input
                          type="number"
                          min={1}
                          value={line.copies}
                          onChange={(e) => setCopies(line.item.id, Number(e.target.value))}
                          style={{ width: 70, textAlign: 'right' }}
                        />
                      </td>
                      <td>
                        <button type="button" className="icon-btn" onClick={() => removeLine(line.item.id)}>
                          <svg viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8" /></svg>
                        </button>
                      </td>
                    </tr>
                  ))}
                  {lines.length === 0 && (
                    <tr><td colSpan={4} className="cell-empty">{t('catalog.labels.noItems')}</td></tr>
                  )}
                </tbody>
              </table>
            </div>

            {template && (
              <div style={{ marginTop: 16 }}>
                <p className="field-hint">{t('catalog.labels.startOffsetHint')}</p>
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: `repeat(${template.columns}, 28px)`,
                    gap: 4,
                  }}
                >
                  {Array.from({ length: gridCells }).map((_, index) => (
                    <button
                      key={index}
                      type="button"
                      onClick={() => setStartOffset(index)}
                      title={String(index + 1)}
                      style={{
                        width: 28,
                        height: 28,
                        borderRadius: 4,
                        border: '1px solid var(--line)',
                        background: index < startOffset ? 'var(--surface-3)' : index === startOffset ? 'var(--accent)' : 'var(--surface)',
                        color: index === startOffset ? 'white' : 'var(--faint)',
                        fontSize: 10,
                        cursor: 'pointer',
                      }}
                    >
                      {index + 1}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <button
              type="button"
              className="btn"
              style={{ marginTop: 16 }}
              onClick={() => void handlePrint()}
              disabled={printing || lines.length === 0 || templateId === ''}
            >
              {t('catalog.labels.print', { count: totalLabels })}
            </button>
          </div>
        </div>

        <div className="card">
          <div className="card-head"><h2>{t('catalog.labels.preview')}</h2></div>
          <div className="card-body">
            {previewUrl ? (
              <img src={previewUrl} alt={t('catalog.labels.preview')} style={{ width: '100%', border: '1px solid var(--line)' }} />
            ) : (
              <div className="empty-state">{t('catalog.labels.noPreview')}</div>
            )}
            <div className="placeholder-note" style={{ marginTop: 14 }}>
              <b>{t('catalog.labels.printingInstructionsTitle')}</b>
              <p style={{ margin: '6px 0 0' }}>{t('catalog.labels.printingInstructionsBody')}</p>
            </div>
          </div>
        </div>
      </div>
    </>
  )
}
