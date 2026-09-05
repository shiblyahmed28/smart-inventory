import i18n from '../i18n'
import { apiFetch } from './client'

export type I18nText = { en: string; bn?: string; [lang: string]: string | undefined }
export type Tracking = 'NONE' | 'LOT' | 'SERIAL'
export type IdentifierKind = 'BARCODE' | 'QR' | 'RFID_EPC' | 'BLE_MAC'
export type IdentifierSource = 'GENERATED' | 'MANUFACTURER' | 'MANUAL'
export type CustomFieldDatatype = 'TEXT' | 'NUMBER' | 'DATE' | 'BOOL' | 'CHOICE'
export type CustomFieldAppliesTo = 'ITEM' | 'LOT' | 'ITEM_UNIT'
export type UomCategory = 'COUNT' | 'WEIGHT' | 'VOLUME' | 'LENGTH' | 'AREA'

export interface Category {
  id: number
  parent: number | null
  code: string
  name_i18n: I18nText
  name: string
  is_active: boolean
  path: string
}

export interface UoM {
  id: number
  code: string
  name_i18n: I18nText
  name: string
  category: UomCategory
  ratio_to_base: string
  is_base_for_category: boolean
}

export interface ItemPackaging {
  id: number
  item: number
  name_i18n: I18nText
  name: string
  qty_in_base: string
  barcode_prefix: string
  is_default_purchase: boolean
  is_default_issue: boolean
}

export interface Identifier {
  id: number
  kind: IdentifierKind
  value: string
  item: number
  is_primary: boolean
  valid_from: string
  valid_to: string | null
  issued_by: number | null
  source: IdentifierSource
}

export interface CustomFieldDefinition {
  id: number
  applies_to: CustomFieldAppliesTo
  key: string
  label_i18n: I18nText
  label: string
  datatype: CustomFieldDatatype
  choices: string[] | null
  is_required: boolean
  is_unique: boolean
  help_text_i18n: I18nText
  display_order: number
  is_active: boolean
}

export interface Item {
  id: number
  sku: string
  name_i18n: I18nText
  name: string
  description_i18n: I18nText
  category: number
  category_name: string
  base_uom: number
  tracking: Tracking
  standard_cost?: string | null
  reorder_point: string | null
  min_qty: string | null
  max_qty: string | null
  lead_time_days: number | null
  shelf_life_days: number | null
  is_active: boolean
  custom_fields: Record<string, unknown>
  packagings: ItemPackaging[]
  identifiers: Identifier[]
}

export interface LabelTemplate {
  id: number
  name: string
  page_size: 'A4' | 'LETTER'
  columns: number
  rows: number
  label_width_mm: string
  label_height_mm: string
  margin_top_mm: string
  margin_left_mm: string
  gutter_x_mm: string
  gutter_y_mm: string
  show_sku: boolean
  show_name: boolean
  show_category: boolean
  show_price: boolean
  barcode_symbology: string
  barcode_height_mm: string
  module_width_mm: string
  is_active: boolean
}

export interface ImportRow {
  row_number: number
  status: 'create' | 'update' | 'error'
  errors: Record<string, string>
  data: Record<string, unknown>
}

export interface ImportReport {
  token: string
  rows: ImportRow[]
  counts: { create: number; update: number; error: number }
}

type Paginated<T> = T[] | { count: number; next: string | null; previous: string | null; results: T[] }

function unwrap<T>(data: Paginated<T>): T[] {
  return Array.isArray(data) ? data : data.results
}

function qs(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, String(value))
  }
  const s = search.toString()
  return s ? `?${s}` : ''
}

// --- Categories ---
export const listCategories = () =>
  apiFetch<Paginated<Category>>('/api/catalog/categories/').then(unwrap)
export const createCategory = (data: Partial<Category>) =>
  apiFetch<Category>('/api/catalog/categories/', { method: 'POST', body: JSON.stringify(data) })
export const updateCategory = (id: number, data: Partial<Category>) =>
  apiFetch<Category>(`/api/catalog/categories/${id}/`, { method: 'PATCH', body: JSON.stringify(data) })
export const deleteCategory = (id: number) =>
  apiFetch<void>(`/api/catalog/categories/${id}/`, { method: 'DELETE' })

// --- UoM ---
export const listUoms = () => apiFetch<Paginated<UoM>>('/api/catalog/uoms/').then(unwrap)

// --- Custom field definitions ---
export const listCustomFieldDefinitions = () =>
  apiFetch<Paginated<CustomFieldDefinition>>('/api/catalog/custom-field-definitions/').then(unwrap)
export const createCustomFieldDefinition = (data: Partial<CustomFieldDefinition>) =>
  apiFetch<CustomFieldDefinition>('/api/catalog/custom-field-definitions/', {
    method: 'POST',
    body: JSON.stringify(data),
  })
export const updateCustomFieldDefinition = (id: number, data: Partial<CustomFieldDefinition>) =>
  apiFetch<CustomFieldDefinition>(`/api/catalog/custom-field-definitions/${id}/`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  })
export const deleteCustomFieldDefinition = (id: number) =>
  apiFetch<void>(`/api/catalog/custom-field-definitions/${id}/`, { method: 'DELETE' })

// --- Items ---
export interface ItemListParams {
  [key: string]: string | number | boolean | undefined
  category?: number
  tracking?: Tracking
  is_active?: boolean
  search?: string
  page?: number
}

export const listItems = (params: ItemListParams = {}) =>
  apiFetch<Paginated<Item>>(`/api/catalog/items/${qs(params)}`).then(unwrap)
export const getItem = (id: number) => apiFetch<Item>(`/api/catalog/items/${id}/`)
export const createItem = (data: Partial<Item>) =>
  apiFetch<Item>('/api/catalog/items/', { method: 'POST', body: JSON.stringify(data) })
export const updateItem = (id: number, data: Partial<Item>) =>
  apiFetch<Item>(`/api/catalog/items/${id}/`, { method: 'PATCH', body: JSON.stringify(data) })
export const deleteItem = (id: number) => apiFetch<void>(`/api/catalog/items/${id}/`, { method: 'DELETE' })
export const generateBarcode = (itemId: number) =>
  apiFetch<Identifier>(`/api/catalog/items/${itemId}/generate-barcode/`, { method: 'POST' })

// --- Item packaging ---
export const createItemPackaging = (data: Partial<ItemPackaging>) =>
  apiFetch<ItemPackaging>('/api/catalog/item-packagings/', { method: 'POST', body: JSON.stringify(data) })
export const updateItemPackaging = (id: number, data: Partial<ItemPackaging>) =>
  apiFetch<ItemPackaging>(`/api/catalog/item-packagings/${id}/`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  })
export const deleteItemPackaging = (id: number) =>
  apiFetch<void>(`/api/catalog/item-packagings/${id}/`, { method: 'DELETE' })

// --- Identifiers ---
export const attachIdentifier = (data: Partial<Identifier>) =>
  apiFetch<Identifier>('/api/catalog/identifiers/', { method: 'POST', body: JSON.stringify(data) })
export const retireIdentifier = (id: number) =>
  apiFetch<void>(`/api/catalog/identifiers/${id}/`, { method: 'DELETE' })

// --- Resolve ---
export const resolveIdentifier = (value: string) =>
  apiFetch<Item>(`/api/catalog/resolve/?value=${encodeURIComponent(value)}`)

// --- Label templates & printing ---
export const listLabelTemplates = () =>
  apiFetch<Paginated<LabelTemplate>>('/api/catalog/label-templates/').then(unwrap)

export interface LabelPrintRequest {
  template_id: number
  items: { item_id: number; copies: number }[]
  start_offset: number
}

export async function printLabelSheet(payload: LabelPrintRequest): Promise<Blob> {
  // Item names are rendered server-side (WeasyPrint), so the current UI
  // language has to be sent explicitly — this is a plain fetch(), not a
  // browser-negotiated page load, so Accept-Language isn't a reliable
  // signal of what the user picked in the app.
  const response = await fetch('/api/catalog/labels/', {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      'X-CSRFToken': getCsrfCookie(),
    },
    body: JSON.stringify({ ...payload, lang: i18n.language }),
  })
  if (!response.ok) throw new Error(`Label print failed: ${response.status}`)
  return response.blob()
}

export function labelPreviewUrl(
  templateId: number,
  items: { item_id: number; copies: number }[],
  startOffset: number,
): string {
  // An <img> tag can't set custom request headers at all, so `lang` has to
  // travel as a query param — otherwise the preview always renders in
  // whatever locale the browser itself defaults to, ignoring the in-app
  // language toggle entirely.
  const params = new URLSearchParams({
    template_id: String(templateId),
    item_ids: items.map((i) => i.item_id).join(','),
    copies: items.map((i) => i.copies).join(','),
    start_offset: String(startOffset),
    lang: i18n.language,
  })
  return `/api/catalog/labels/preview/?${params.toString()}`
}

function getCsrfCookie(): string {
  const match = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/)
  return match ? decodeURIComponent(match[1]) : ''
}

// --- Bulk import ---
export async function importDryRun(file: File): Promise<ImportReport> {
  const formData = new FormData()
  formData.append('file', file)
  const response = await fetch('/api/catalog/import/', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'X-CSRFToken': getCsrfCookie() },
    body: formData,
  })
  const data = await response.json()
  if (!response.ok) throw new Error(data.detail || 'Import failed.')
  return data as ImportReport
}

export const importConfirm = (token: string, filename: string) =>
  apiFetch<{ created: number; updated: number; total: number }>('/api/catalog/import/confirm/', {
    method: 'POST',
    body: JSON.stringify({ token, filename }),
  })
