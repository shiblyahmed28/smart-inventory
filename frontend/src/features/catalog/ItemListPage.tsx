import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import type { Category, Item, Tracking } from '../../api/catalog'
import { listCategories, listItems } from '../../api/catalog'

const TRACKING_OPTIONS: Tracking[] = ['NONE', 'LOT', 'SERIAL']

export function ItemListPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [items, setItems] = useState<Item[] | null>(null)
  const [categories, setCategories] = useState<Category[]>([])
  const [search, setSearch] = useState('')
  const [categoryFilter, setCategoryFilter] = useState<number | ''>('')
  const [trackingFilter, setTrackingFilter] = useState<Tracking | ''>('')
  const [selected, setSelected] = useState<Set<number>>(new Set())

  useEffect(() => {
    void listCategories().then(setCategories)
  }, [])

  useEffect(() => {
    const handle = setTimeout(() => {
      void listItems({
        search: search || undefined,
        category: categoryFilter || undefined,
        tracking: trackingFilter || undefined,
      }).then(setItems)
    }, 250)
    return () => clearTimeout(handle)
  }, [search, categoryFilter, trackingFilter])

  const categoryTree = useMemo(() => categories.filter((c) => c.is_active), [categories])

  function toggleSelected(id: number) {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function printSelected() {
    navigate('/catalog/labels', { state: { itemIds: Array.from(selected) } })
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('catalog.items.title')}</h1>
          <p>{t('catalog.items.subtitle')}</p>
        </div>
        <div className="filters">
          {selected.size > 0 && (
            <button type="button" className="filter" onClick={printSelected}>
              {t('catalog.items.printSelected', { count: selected.size })}
            </button>
          )}
          <Link to="/catalog/import" className="filter">{t('catalog.import.title')}</Link>
          <Link to="/catalog/items/new" className="btn">{t('catalog.items.addItem')}</Link>
        </div>
      </div>

      <div className="card">
        <div className="card-body">
          <div className="field-row" style={{ marginBottom: 16 }}>
            <div className="field">
              <label htmlFor="item-search">{t('catalog.items.search')}</label>
              <input
                id="item-search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={t('catalog.items.searchPlaceholder')}
              />
            </div>
            <div className="field">
              <label htmlFor="item-category-filter">{t('catalog.items.filterCategory')}</label>
              <select
                id="item-category-filter"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value ? Number(e.target.value) : '')}
              >
                <option value="">{t('common.all')}</option>
                {categoryTree.map((c) => (
                  <option key={c.id} value={c.id}>{c.path}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="item-tracking-filter">{t('catalog.items.filterTracking')}</label>
              <select
                id="item-tracking-filter"
                value={trackingFilter}
                onChange={(e) => setTrackingFilter(e.target.value as Tracking | '')}
              >
                <option value="">{t('common.all')}</option>
                {TRACKING_OPTIONS.map((tr) => (
                  <option key={tr} value={tr}>{t(`catalog.itemForm.trackingOptions.${tr}`)}</option>
                ))}
              </select>
            </div>
          </div>

          {items === null ? (
            <div className="empty-state">{t('common.loading')}</div>
          ) : items.length === 0 ? (
            <div className="empty-state">{t('catalog.items.noResults')}</div>
          ) : (
            <div className="tbl-wrap">
              <table>
                <thead>
                  <tr>
                    <th></th>
                    <th>{t('catalog.items.sku')}</th>
                    <th>{t('catalog.items.name')}</th>
                    <th>{t('catalog.items.category')}</th>
                    <th>{t('catalog.items.tracking')}</th>
                    <th>{t('common.active')}</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={item.id} className="clickable" onClick={() => navigate(`/catalog/items/${item.id}`)}>
                      <td onClick={(e) => e.stopPropagation()}>
                        <input
                          type="checkbox"
                          checked={selected.has(item.id)}
                          onChange={() => toggleSelected(item.id)}
                          aria-label={t('catalog.items.selectRow', { sku: item.sku })}
                        />
                      </td>
                      <td className="cell-mono">{item.sku}</td>
                      <td>{item.name}</td>
                      <td>{item.category_name}</td>
                      <td><span className="tag tag-info">{t(`catalog.itemForm.trackingOptions.${item.tracking}`)}</span></td>
                      <td>{item.is_active ? <span className="tag tag-ok">{t('common.active')}</span> : <span className="tag tag-danger">{t('common.inactive')}</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </>
  )
}
