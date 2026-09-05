import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { ImportReport } from '../../api/catalog'
import { importConfirm, importDryRun } from '../../api/catalog'

export function BulkImportPage() {
  const { t } = useTranslation()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [report, setReport] = useState<ImportReport | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<{ created: number; updated: number; total: number } | null>(null)

  async function handleDryRun() {
    if (!file) return
    setBusy(true)
    setError(null)
    setResult(null)
    try {
      const loaded = await importDryRun(file)
      setReport(loaded)
    } catch (err) {
      setError(err instanceof Error ? err.message : t('catalog.import.dryRunError'))
    } finally {
      setBusy(false)
    }
  }

  async function handleApply() {
    if (!report || !file) return
    setBusy(true)
    setError(null)
    try {
      const applied = await importConfirm(report.token, file.name)
      setResult(applied)
      setReport(null)
      setFile(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
    } catch (err) {
      setError(err instanceof Error ? err.message : t('catalog.import.applyError'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('catalog.import.title')}</h1>
          <p>{t('catalog.import.subtitle')}</p>
        </div>
      </div>

      <div className="card">
        <div className="card-body">
          <p className="field-hint" style={{ marginBottom: 12 }}>{t('catalog.import.columnsHelp')}</p>
          <div className="field">
            <label htmlFor="import-file">{t('catalog.import.uploadFile')}</label>
            <input
              id="import-file"
              ref={fileInputRef}
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => {
                setFile(e.target.files?.[0] ?? null)
                setReport(null)
                setResult(null)
              }}
            />
          </div>
          {error && <div className="field-error" style={{ marginBottom: 12 }}>{error}</div>}
          {result && (
            <div className="field-hint" style={{ color: 'var(--ok)', marginBottom: 12 }}>
              {t('catalog.import.success', { created: result.created, updated: result.updated })}
            </div>
          )}
          <button type="button" className="btn" onClick={() => void handleDryRun()} disabled={!file || busy}>
            {t('catalog.import.dryRun')}
          </button>
        </div>
      </div>

      {report && (
        <div className="card">
          <div className="card-head">
            <h2>{t('catalog.import.dryRunResults')}</h2>
            <p>
              {t('catalog.import.createCount', { count: report.counts.create })} ·{' '}
              {t('catalog.import.updateCount', { count: report.counts.update })} ·{' '}
              {t('catalog.import.errorCount', { count: report.counts.error })}
            </p>
          </div>
          <div className="card-body">
            <div className="tbl-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t('catalog.import.rowNumber')}</th>
                    <th>{t('catalog.import.status')}</th>
                    <th>{t('catalog.import.errors')}</th>
                  </tr>
                </thead>
                <tbody>
                  {report.rows.map((row) => (
                    <tr key={row.row_number} style={row.status === 'error' ? { background: 'var(--danger-tint)' } : undefined}>
                      <td className="cell-mono">{row.row_number}</td>
                      <td>
                        <span className={`tag ${row.status === 'error' ? 'tag-danger' : row.status === 'update' ? 'tag-info' : 'tag-ok'}`}>
                          {t(`catalog.import.statusOptions.${row.status}`)}
                        </span>
                      </td>
                      <td>
                        {Object.entries(row.errors).map(([field, message]) => (
                          <div key={field}>
                            <b>{field}</b>: {message}
                          </div>
                        ))}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <button
              type="button"
              className="btn"
              style={{ marginTop: 14 }}
              onClick={() => void handleApply()}
              disabled={busy || report.counts.error > 0}
            >
              {t('catalog.import.apply')}
            </button>
            {report.counts.error > 0 && (
              <p className="field-error" style={{ marginTop: 8 }}>{t('catalog.import.blockedByErrors')}</p>
            )}
          </div>
        </div>
      )}
    </>
  )
}
