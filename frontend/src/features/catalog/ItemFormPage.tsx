import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router-dom'
import type {
  Category,
  CustomFieldDefinition,
  Identifier,
  IdentifierKind,
  IdentifierSource,
  Item,
  ItemPackaging,
  Tracking,
  UoM,
} from '../../api/catalog'
import {
  attachIdentifier,
  createItem,
  createItemPackaging,
  deleteItemPackaging,
  generateBarcode,
  getItem,
  listCategories,
  listCustomFieldDefinitions,
  listUoms,
  retireIdentifier,
  updateItem,
  updateItemPackaging,
} from '../../api/catalog'
import { ApiError } from '../../api/client'
import { useSession } from '../../app/SessionContext'

const TRACKING_OPTIONS: Tracking[] = ['NONE', 'LOT', 'SERIAL']
const IDENTIFIER_KINDS: IdentifierKind[] = ['BARCODE', 'QR', 'RFID_EPC', 'BLE_MAC']

function firstErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError && err.detail && typeof err.detail === 'object') {
    const detail = err.detail as Record<string, string[] | string>
    const firstKey = Object.keys(detail)[0]
    if (firstKey) return ([] as string[]).concat(detail[firstKey]).join(' ')
  }
  return fallback
}

export function ItemFormPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { session } = useSession()
  const { id } = useParams<{ id: string }>()
  const isNew = id === 'new'
  const itemId = isNew ? null : Number(id)

  const canViewCosts = session?.permissions.includes('core.view_costs') ?? false

  const [item, setItem] = useState<Item | null>(null)
  const [categories, setCategories] = useState<Category[]>([])
  const [uoms, setUoms] = useState<UoM[]>([])
  const [customFieldDefs, setCustomFieldDefs] = useState<CustomFieldDefinition[]>([])
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const [autoSku, setAutoSku] = useState(isNew)
  const [sku, setSku] = useState('')
  const [nameEn, setNameEn] = useState('')
  const [nameBn, setNameBn] = useState('')
  const [descriptionEn, setDescriptionEn] = useState('')
  const [descriptionBn, setDescriptionBn] = useState('')
  const [category, setCategory] = useState<number | ''>('')
  const [baseUom, setBaseUom] = useState<number | ''>('')
  const [tracking, setTracking] = useState<Tracking>('NONE')
  const [reorderPoint, setReorderPoint] = useState('')
  const [minQty, setMinQty] = useState('')
  const [maxQty, setMaxQty] = useState('')
  const [leadTimeDays, setLeadTimeDays] = useState('')
  const [shelfLifeDays, setShelfLifeDays] = useState('')
  const [standardCost, setStandardCost] = useState('')
  const [isActive, setIsActive] = useState(true)
  const [customFieldValues, setCustomFieldValues] = useState<Record<string, unknown>>({})

  useEffect(() => {
    void listCategories().then(setCategories)
    void listUoms().then(setUoms)
    void listCustomFieldDefinitions().then((defs) =>
      setCustomFieldDefs(defs.filter((d) => d.applies_to === 'ITEM' && d.is_active)),
    )
  }, [])

  useEffect(() => {
    if (itemId === null) return
    void getItem(itemId).then((loaded) => {
      setItem(loaded)
      setSku(loaded.sku)
      setNameEn(loaded.name_i18n.en)
      setNameBn(loaded.name_i18n.bn ?? '')
      setDescriptionEn(loaded.description_i18n.en ?? '')
      setDescriptionBn(loaded.description_i18n.bn ?? '')
      setCategory(loaded.category)
      setBaseUom(loaded.base_uom)
      setTracking(loaded.tracking)
      setReorderPoint(loaded.reorder_point ?? '')
      setMinQty(loaded.min_qty ?? '')
      setMaxQty(loaded.max_qty ?? '')
      setLeadTimeDays(loaded.lead_time_days?.toString() ?? '')
      setShelfLifeDays(loaded.shelf_life_days?.toString() ?? '')
      setStandardCost(loaded.standard_cost ?? '')
      setIsActive(loaded.is_active)
      setCustomFieldValues(loaded.custom_fields)
    })
  }, [itemId])

  async function reloadItem() {
    if (itemId !== null) setItem(await getItem(itemId))
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    const payload: Partial<Item> = {
      sku: autoSku ? '' : sku,
      name_i18n: nameBn ? { en: nameEn, bn: nameBn } : { en: nameEn },
      description_i18n: descriptionBn ? { en: descriptionEn, bn: descriptionBn } : { en: descriptionEn },
      category: category === '' ? undefined : category,
      base_uom: baseUom === '' ? undefined : baseUom,
      tracking,
      reorder_point: reorderPoint || null,
      min_qty: minQty || null,
      max_qty: maxQty || null,
      lead_time_days: leadTimeDays ? Number(leadTimeDays) : null,
      shelf_life_days: shelfLifeDays ? Number(shelfLifeDays) : null,
      is_active: isActive,
      custom_fields: customFieldValues,
    }
    if (canViewCosts) payload.standard_cost = standardCost || null

    try {
      if (itemId === null) {
        const created = await createItem(payload)
        navigate(`/catalog/items/${created.id}`, { replace: true })
      } else {
        await updateItem(itemId, payload)
        await reloadItem()
      }
    } catch (err) {
      setError(firstErrorMessage(err, t('catalog.itemForm.saveError')))
    } finally {
      setSaving(false)
    }
  }

  function renderCustomField(def: CustomFieldDefinition) {
    const value = customFieldValues[def.key]
    const set = (v: unknown) => setCustomFieldValues((prev) => ({ ...prev, [def.key]: v }))
    if (def.datatype === 'BOOL') {
      return (
        <label className="checkbox-field" key={def.id}>
          <input type="checkbox" checked={Boolean(value)} onChange={(e) => set(e.target.checked)} />
          {def.label}
          {def.is_required && ' *'}
        </label>
      )
    }
    return (
      <div className="field" key={def.id}>
        <label htmlFor={`cf-${def.key}`}>
          {def.label}
          {def.is_required && ' *'}
        </label>
        {def.datatype === 'CHOICE' ? (
          <select id={`cf-${def.key}`} value={(value as string) ?? ''} onChange={(e) => set(e.target.value)}>
            <option value="">—</option>
            {(def.choices ?? []).map((choice) => (
              <option key={choice} value={choice}>{choice}</option>
            ))}
          </select>
        ) : (
          <input
            id={`cf-${def.key}`}
            type={def.datatype === 'NUMBER' ? 'number' : def.datatype === 'DATE' ? 'date' : 'text'}
            value={(value as string) ?? ''}
            onChange={(e) => set(e.target.value)}
          />
        )}
        {def.help_text_i18n.en && <span className="field-hint">{def.help_text_i18n.en}</span>}
      </div>
    )
  }

  if (itemId !== null && item === null) {
    return <div className="empty-state">{t('common.loading')}</div>
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{isNew ? t('catalog.itemForm.createTitle') : item?.sku}</h1>
          <p>{isNew ? t('catalog.itemForm.createSubtitle') : item?.name}</p>
        </div>
      </div>

      <div className="card">
        <form className="card-body" onSubmit={handleSubmit}>
          {error && <div className="field-error" style={{ marginBottom: 12 }}>{error}</div>}

          <h2 className="section-title">{t('catalog.itemForm.sections.basics')}</h2>
          <label className="checkbox-field">
            <input type="checkbox" checked={autoSku} onChange={(e) => setAutoSku(e.target.checked)} />
            {t('catalog.itemForm.autoSku')}
          </label>
          {!autoSku && (
            <div className="field">
              <label htmlFor="item-sku">{t('catalog.itemForm.sku')}</label>
              <input id="item-sku" value={sku} onChange={(e) => setSku(e.target.value)} />
            </div>
          )}
          <div className="field-row">
            <div className="field">
              <label htmlFor="item-name-en">{t('catalog.categories.nameEn')}</label>
              <input id="item-name-en" value={nameEn} onChange={(e) => setNameEn(e.target.value)} required />
            </div>
            <div className="field">
              <label htmlFor="item-name-bn">{t('catalog.categories.nameBn')}</label>
              <input id="item-name-bn" value={nameBn} onChange={(e) => setNameBn(e.target.value)} />
            </div>
          </div>
          <div className="field-row">
            <div className="field">
              <label htmlFor="item-desc-en">{t('catalog.itemForm.descriptionEn')}</label>
              <textarea id="item-desc-en" value={descriptionEn} onChange={(e) => setDescriptionEn(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="item-desc-bn">{t('catalog.itemForm.descriptionBn')}</label>
              <textarea id="item-desc-bn" value={descriptionBn} onChange={(e) => setDescriptionBn(e.target.value)} />
            </div>
          </div>
          <div className="field-row">
            <div className="field">
              <label htmlFor="item-category">{t('catalog.items.category')}</label>
              <select id="item-category" value={category} onChange={(e) => setCategory(Number(e.target.value))} required>
                <option value="">—</option>
                {categories.filter((c) => c.is_active).map((c) => (
                  <option key={c.id} value={c.id}>{c.path}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="item-base-uom">{t('catalog.itemForm.baseUom')}</label>
              <select id="item-base-uom" value={baseUom} onChange={(e) => setBaseUom(Number(e.target.value))} required>
                <option value="">—</option>
                {uoms.map((u) => (
                  <option key={u.id} value={u.id}>{u.name} ({u.code})</option>
                ))}
              </select>
            </div>
          </div>
          <div className="field">
            <label htmlFor="item-tracking">{t('catalog.items.tracking')}</label>
            <select id="item-tracking" value={tracking} onChange={(e) => setTracking(e.target.value as Tracking)}>
              {TRACKING_OPTIONS.map((tr) => (
                <option key={tr} value={tr}>{t(`catalog.itemForm.trackingOptions.${tr}`)}</option>
              ))}
            </select>
            <span className="field-hint">{t(`catalog.itemForm.trackingHelp.${tracking}`)}</span>
            {!isNew && <span className="field-hint">{t('catalog.itemForm.trackingWarning')}</span>}
          </div>
          <label className="checkbox-field">
            <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
            {t('common.active')}
          </label>

          <h2 className="section-title">{t('catalog.itemForm.sections.stockRules')}</h2>
          <div className="field-row">
            <div className="field">
              <label htmlFor="item-reorder">{t('catalog.itemForm.reorderPoint')}</label>
              <input id="item-reorder" type="number" step="any" value={reorderPoint} onChange={(e) => setReorderPoint(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="item-min-qty">{t('catalog.itemForm.minQty')}</label>
              <input id="item-min-qty" type="number" step="any" value={minQty} onChange={(e) => setMinQty(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="item-max-qty">{t('catalog.itemForm.maxQty')}</label>
              <input id="item-max-qty" type="number" step="any" value={maxQty} onChange={(e) => setMaxQty(e.target.value)} />
            </div>
          </div>
          <div className="field-row">
            <div className="field">
              <label htmlFor="item-lead-time">{t('catalog.itemForm.leadTimeDays')}</label>
              <input id="item-lead-time" type="number" value={leadTimeDays} onChange={(e) => setLeadTimeDays(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="item-shelf-life">{t('catalog.itemForm.shelfLifeDays')}</label>
              <input id="item-shelf-life" type="number" value={shelfLifeDays} onChange={(e) => setShelfLifeDays(e.target.value)} />
            </div>
          </div>

          {canViewCosts && (
            <>
              <h2 className="section-title">{t('catalog.itemForm.sections.cost')}</h2>
              <div className="field">
                <label htmlFor="item-cost">{t('catalog.itemForm.standardCost')}</label>
                <input id="item-cost" type="number" step="any" value={standardCost} onChange={(e) => setStandardCost(e.target.value)} />
              </div>
            </>
          )}

          {customFieldDefs.length > 0 && (
            <>
              <h2 className="section-title">{t('catalog.itemForm.sections.customFields')}</h2>
              {customFieldDefs.map(renderCustomField)}
            </>
          )}

          <div style={{ marginTop: 18 }}>
            <button type="submit" className="btn" disabled={saving}>
              {isNew ? t('common.create') : t('common.save')}
            </button>
          </div>
        </form>
      </div>

      {item && <PackagingSection item={item} onChange={reloadItem} />}
      {item && <IdentifiersSection item={item} onChange={reloadItem} />}
    </>
  )
}

function PackagingSection({ item, onChange }: { item: Item; onChange: () => Promise<void> }) {
  const { t } = useTranslation()
  const [rows, setRows] = useState(item.packagings)
  const [adding, setAdding] = useState(false)
  const [newName, setNewName] = useState('')
  const [newQty, setNewQty] = useState('')

  useEffect(() => setRows(item.packagings), [item.packagings])

  async function handleAdd() {
    await createItemPackaging({ item: item.id, name_i18n: { en: newName }, qty_in_base: newQty })
    setNewName('')
    setNewQty('')
    setAdding(false)
    await onChange()
  }

  async function handleQtyChange(pkg: ItemPackaging, qty: string) {
    setRows((prev) => prev.map((r) => (r.id === pkg.id ? { ...r, qty_in_base: qty } : r)))
  }

  async function handleQtyBlur(pkg: ItemPackaging, qty: string) {
    await updateItemPackaging(pkg.id, { qty_in_base: qty })
    await onChange()
  }

  async function handleRemove(pkg: ItemPackaging) {
    await deleteItemPackaging(pkg.id)
    await onChange()
  }

  return (
    <div className="card">
      <div className="card-head">
        <h2>{t('catalog.itemForm.sections.packaging')}</h2>
      </div>
      <div className="card-body">
        <div className="tbl-wrap">
          <table>
            <thead>
              <tr>
                <th>{t('catalog.itemForm.packagingName')}</th>
                <th className="r">{t('catalog.itemForm.qtyInBase')}</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((pkg) => (
                <tr key={pkg.id}>
                  <td>{pkg.name}</td>
                  <td className="cell-num">
                    <input
                      type="number"
                      step="any"
                      value={pkg.qty_in_base}
                      onChange={(e) => void handleQtyChange(pkg, e.target.value)}
                      onBlur={(e) => void handleQtyBlur(pkg, e.target.value)}
                      style={{ width: 90, textAlign: 'right' }}
                    />
                  </td>
                  <td>
                    <button type="button" className="icon-btn" onClick={() => void handleRemove(pkg)}>
                      <svg viewBox="0 0 16 16"><path d="M3 4h10M6 4V3h4v1M5 4l1 9h4l1-9" /></svg>
                    </button>
                  </td>
                </tr>
              ))}
              {rows.length === 0 && !adding && (
                <tr><td colSpan={3} className="cell-empty">{t('catalog.itemForm.noPackaging')}</td></tr>
              )}
            </tbody>
          </table>
        </div>
        {adding ? (
          <div className="field-row" style={{ marginTop: 12 }}>
            <div className="field">
              <label htmlFor="pkg-name">{t('catalog.itemForm.packagingName')}</label>
              <input id="pkg-name" value={newName} onChange={(e) => setNewName(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="pkg-qty">{t('catalog.itemForm.qtyInBase')}</label>
              <input id="pkg-qty" type="number" step="any" value={newQty} onChange={(e) => setNewQty(e.target.value)} />
            </div>
            <div style={{ display: 'flex', alignItems: 'flex-end', gap: 8, marginBottom: 14 }}>
              <button type="button" className="btn btn-sm" onClick={() => void handleAdd()} disabled={!newName || !newQty}>
                {t('common.add')}
              </button>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setAdding(false)}>
                {t('common.cancel')}
              </button>
            </div>
          </div>
        ) : (
          <button type="button" className="btn btn-secondary btn-sm" style={{ marginTop: 12 }} onClick={() => setAdding(true)}>
            {t('catalog.itemForm.addPackaging')}
          </button>
        )}
      </div>
    </div>
  )
}

function IdentifiersSection({ item, onChange }: { item: Item; onChange: () => Promise<void> }) {
  const { t } = useTranslation()
  const [attaching, setAttaching] = useState(false)
  const [kind, setKind] = useState<IdentifierKind>('BARCODE')
  const [value, setValue] = useState('')
  const [source, setSource] = useState<IdentifierSource>('MANUFACTURER')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleGenerate() {
    setBusy(true)
    setError(null)
    try {
      await generateBarcode(item.id)
      await onChange()
    } catch (err) {
      setError(firstErrorMessage(err, t('catalog.itemForm.identifierError')))
    } finally {
      setBusy(false)
    }
  }

  async function handleAttach() {
    setBusy(true)
    setError(null)
    try {
      await attachIdentifier({ item: item.id, kind, value, source })
      setValue('')
      setAttaching(false)
      await onChange()
    } catch (err) {
      setError(firstErrorMessage(err, t('catalog.itemForm.identifierError')))
    } finally {
      setBusy(false)
    }
  }

  async function handleRetire(identifier: Identifier) {
    if (!window.confirm(t('catalog.itemForm.confirmRetire', { value: identifier.value }))) return
    await retireIdentifier(identifier.id)
    await onChange()
  }

  const active = item.identifiers.filter((i) => i.valid_to === null)

  return (
    <div className="card">
      <div className="card-head">
        <h2>{t('catalog.itemForm.sections.identifiers')}</h2>
      </div>
      <div className="card-body">
        {error && <div className="field-error" style={{ marginBottom: 12 }}>{error}</div>}
        <div className="tbl-wrap">
          <table>
            <thead>
              <tr>
                <th>{t('catalog.itemForm.kind')}</th>
                <th>{t('catalog.itemForm.value')}</th>
                <th>{t('catalog.itemForm.source')}</th>
                <th></th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {active.map((identifier) => (
                <tr key={identifier.id}>
                  <td><span className="tag tag-accent">{identifier.kind}</span></td>
                  <td className="cell-mono">{identifier.value}</td>
                  <td>{t(`catalog.itemForm.sourceOptions.${identifier.source}`)}</td>
                  <td>{identifier.is_primary && <span className="tag tag-ok">{t('catalog.itemForm.primary')}</span>}</td>
                  <td>
                    <button type="button" className="icon-btn" title={t('catalog.itemForm.retire')} onClick={() => void handleRetire(identifier)}>
                      <svg viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8" /></svg>
                    </button>
                  </td>
                </tr>
              ))}
              {active.length === 0 && (
                <tr><td colSpan={5} className="cell-empty">{t('catalog.itemForm.noIdentifiers')}</td></tr>
              )}
            </tbody>
          </table>
        </div>

        <div style={{ display: 'flex', gap: 8, marginTop: 12, flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-sm" onClick={() => void handleGenerate()} disabled={busy}>
            {t('catalog.itemForm.generateBarcode')}
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setAttaching((v) => !v)}>
            {t('catalog.itemForm.attachExisting')}
          </button>
        </div>

        {attaching && (
          <div className="field-row" style={{ marginTop: 12 }}>
            <div className="field">
              <label htmlFor="ident-kind">{t('catalog.itemForm.kind')}</label>
              <select id="ident-kind" value={kind} onChange={(e) => setKind(e.target.value as IdentifierKind)}>
                {IDENTIFIER_KINDS.map((k) => (
                  <option key={k} value={k}>{k}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="ident-value">{t('catalog.itemForm.value')}</label>
              <input id="ident-value" value={value} onChange={(e) => setValue(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="ident-source">{t('catalog.itemForm.source')}</label>
              <select id="ident-source" value={source} onChange={(e) => setSource(e.target.value as IdentifierSource)}>
                <option value="MANUFACTURER">{t('catalog.itemForm.sourceOptions.MANUFACTURER')}</option>
                <option value="MANUAL">{t('catalog.itemForm.sourceOptions.MANUAL')}</option>
              </select>
            </div>
            <div style={{ display: 'flex', alignItems: 'flex-end', gap: 8, marginBottom: 14 }}>
              <button type="button" className="btn btn-sm" onClick={() => void handleAttach()} disabled={!value || busy}>
                {t('common.add')}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
