import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import type { CustomFieldAppliesTo, CustomFieldDatatype, CustomFieldDefinition } from '../../api/catalog'
import {
  createCustomFieldDefinition,
  deleteCustomFieldDefinition,
  listCustomFieldDefinitions,
  updateCustomFieldDefinition,
} from '../../api/catalog'
import { ApiError } from '../../api/client'

const APPLIES_TO: CustomFieldAppliesTo[] = ['ITEM', 'LOT', 'ITEM_UNIT']
const DATATYPES: CustomFieldDatatype[] = ['TEXT', 'NUMBER', 'DATE', 'BOOL', 'CHOICE']

interface FormState {
  applies_to: CustomFieldAppliesTo
  key: string
  labelEn: string
  labelBn: string
  datatype: CustomFieldDatatype
  choicesText: string
  is_required: boolean
  is_unique: boolean
  is_active: boolean
}

function emptyForm(): FormState {
  return {
    applies_to: 'ITEM',
    key: '',
    labelEn: '',
    labelBn: '',
    datatype: 'TEXT',
    choicesText: '',
    is_required: false,
    is_unique: false,
    is_active: true,
  }
}

function toFormState(def: CustomFieldDefinition): FormState {
  return {
    applies_to: def.applies_to,
    key: def.key,
    labelEn: def.label_i18n.en,
    labelBn: def.label_i18n.bn ?? '',
    datatype: def.datatype,
    choicesText: (def.choices ?? []).join(', '),
    is_required: def.is_required,
    is_unique: def.is_unique,
    is_active: def.is_active,
  }
}

export function CustomFieldDefinitionsPage() {
  const { t } = useTranslation()
  const [definitions, setDefinitions] = useState<CustomFieldDefinition[] | null>(null)
  const [editing, setEditing] = useState<CustomFieldDefinition | null>(null)
  const [form, setForm] = useState<FormState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function reload() {
    setDefinitions(await listCustomFieldDefinitions())
  }

  useEffect(() => {
    void reload()
  }, [])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!form) return
    setSaving(true)
    setError(null)
    const label_i18n = form.labelBn ? { en: form.labelEn, bn: form.labelBn } : { en: form.labelEn }
    const choices =
      form.datatype === 'CHOICE'
        ? form.choicesText.split(',').map((c) => c.trim()).filter(Boolean)
        : null
    const payload = {
      applies_to: form.applies_to,
      key: form.key,
      label_i18n,
      datatype: form.datatype,
      choices,
      is_required: form.is_required,
      is_unique: form.is_unique,
      is_active: form.is_active,
    }
    try {
      if (editing) {
        await updateCustomFieldDefinition(editing.id, payload)
      } else {
        await createCustomFieldDefinition(payload)
      }
      setForm(null)
      setEditing(null)
      await reload()
    } catch (err) {
      if (err instanceof ApiError && err.detail && typeof err.detail === 'object') {
        const detail = err.detail as Record<string, string[] | string>
        const firstKey = Object.keys(detail)[0]
        setError(firstKey ? ([] as string[]).concat(detail[firstKey]).join(' ') : t('catalog.customFields.saveError'))
      } else {
        setError(t('catalog.customFields.saveError'))
      }
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(def: CustomFieldDefinition) {
    if (!window.confirm(t('catalog.customFields.confirmDelete', { key: def.key }))) return
    await deleteCustomFieldDefinition(def.id)
    await reload()
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('catalog.customFields.title')}</h1>
          <p>{t('catalog.customFields.subtitle')}</p>
        </div>
        <div className="filters">
          <button
            type="button"
            className="btn"
            onClick={() => {
              setEditing(null)
              setForm(emptyForm())
              setError(null)
            }}
          >
            {t('catalog.customFields.add')}
          </button>
        </div>
      </div>

      <div className="card">
        <div className="card-body">
          {definitions === null ? (
            <div className="empty-state">{t('common.loading')}</div>
          ) : definitions.length === 0 ? (
            <div className="empty-state">{t('catalog.customFields.empty')}</div>
          ) : (
            <div className="tbl-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t('catalog.customFields.appliesTo')}</th>
                    <th>{t('catalog.customFields.key')}</th>
                    <th>{t('catalog.customFields.label')}</th>
                    <th>{t('catalog.customFields.datatype')}</th>
                    <th>{t('catalog.customFields.required')}</th>
                    <th>{t('catalog.customFields.unique')}</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {definitions.map((def) => (
                    <tr key={def.id}>
                      <td><span className="tag tag-info">{t(`catalog.customFields.appliesToOptions.${def.applies_to}`)}</span></td>
                      <td className="cell-mono">{def.key}</td>
                      <td>{def.label}</td>
                      <td>{t(`catalog.customFields.datatypeOptions.${def.datatype}`)}</td>
                      <td>{def.is_required ? t('common.yes') : t('common.no')}</td>
                      <td>{def.is_unique ? t('common.yes') : t('common.no')}</td>
                      <td>
                        <button
                          type="button"
                          className="icon-btn"
                          title={t('common.edit')}
                          onClick={() => {
                            setEditing(def)
                            setForm(toFormState(def))
                            setError(null)
                          }}
                        >
                          <svg viewBox="0 0 16 16"><path d="M3 13l1-4 8-8 3 3-8 8-4 1z" /></svg>
                        </button>
                        <button type="button" className="icon-btn" title={t('common.delete')} onClick={() => void handleDelete(def)}>
                          <svg viewBox="0 0 16 16"><path d="M3 4h10M6 4V3h4v1M5 4l1 9h4l1-9" /></svg>
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {form && (
        <div className="modal-backdrop" onClick={() => setForm(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <form onSubmit={handleSubmit}>
              <div className="modal-head">
                <h2>{editing ? t('common.edit') : t('catalog.customFields.add')}</h2>
              </div>
              <div className="modal-body">
                {error && <div className="field-error" style={{ marginBottom: 12 }}>{error}</div>}
                <div className="field-row">
                  <div className="field">
                    <label htmlFor="cf-applies-to">{t('catalog.customFields.appliesTo')}</label>
                    <select
                      id="cf-applies-to"
                      value={form.applies_to}
                      onChange={(e) => setForm({ ...form, applies_to: e.target.value as CustomFieldAppliesTo })}
                    >
                      {APPLIES_TO.map((v) => (
                        <option key={v} value={v}>{t(`catalog.customFields.appliesToOptions.${v}`)}</option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="cf-key">{t('catalog.customFields.key')}</label>
                    <input id="cf-key" value={form.key} onChange={(e) => setForm({ ...form, key: e.target.value })} required />
                  </div>
                </div>
                <div className="field-row">
                  <div className="field">
                    <label htmlFor="cf-label-en">{t('catalog.categories.nameEn')}</label>
                    <input
                      id="cf-label-en"
                      value={form.labelEn}
                      onChange={(e) => setForm({ ...form, labelEn: e.target.value })}
                      required
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="cf-label-bn">{t('catalog.categories.nameBn')}</label>
                    <input id="cf-label-bn" value={form.labelBn} onChange={(e) => setForm({ ...form, labelBn: e.target.value })} />
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="cf-datatype">{t('catalog.customFields.datatype')}</label>
                  <select
                    id="cf-datatype"
                    value={form.datatype}
                    onChange={(e) => setForm({ ...form, datatype: e.target.value as CustomFieldDatatype })}
                  >
                    {DATATYPES.map((v) => (
                      <option key={v} value={v}>{t(`catalog.customFields.datatypeOptions.${v}`)}</option>
                    ))}
                  </select>
                </div>
                {form.datatype === 'CHOICE' && (
                  <div className="field">
                    <label htmlFor="cf-choices">{t('catalog.customFields.choices')}</label>
                    <input
                      id="cf-choices"
                      value={form.choicesText}
                      onChange={(e) => setForm({ ...form, choicesText: e.target.value })}
                      placeholder={t('catalog.customFields.choicesPlaceholder')}
                    />
                    <span className="field-hint">{t('catalog.customFields.choicesHint')}</span>
                  </div>
                )}
                <label className="checkbox-field">
                  <input
                    type="checkbox"
                    checked={form.is_required}
                    onChange={(e) => setForm({ ...form, is_required: e.target.checked })}
                  />
                  {t('catalog.customFields.required')}
                </label>
                <label className="checkbox-field">
                  <input
                    type="checkbox"
                    checked={form.is_unique}
                    onChange={(e) => setForm({ ...form, is_unique: e.target.checked })}
                  />
                  {t('catalog.customFields.unique')}
                </label>
                {form.is_unique && <p className="field-hint">{t('catalog.customFields.uniqueHint')}</p>}
                <label className="checkbox-field">
                  <input
                    type="checkbox"
                    checked={form.is_active}
                    onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
                  />
                  {t('common.active')}
                </label>
              </div>
              <div className="modal-foot">
                <button type="button" className="btn btn-secondary" onClick={() => setForm(null)}>
                  {t('common.cancel')}
                </button>
                <button type="submit" className="btn" disabled={saving}>
                  {t('common.save')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  )
}
