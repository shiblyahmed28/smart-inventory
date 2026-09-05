import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import type { Category } from '../../api/catalog'
import { createCategory, deleteCategory, listCategories, updateCategory } from '../../api/catalog'
import { ApiError } from '../../api/client'

interface TreeNode extends Category {
  children: TreeNode[]
}

function buildTree(categories: Category[]): TreeNode[] {
  const nodes = new Map<number, TreeNode>()
  for (const category of categories) nodes.set(category.id, { ...category, children: [] })
  const roots: TreeNode[] = []
  for (const category of categories) {
    const node = nodes.get(category.id)!
    if (category.parent !== null && nodes.has(category.parent)) {
      nodes.get(category.parent)!.children.push(node)
    } else {
      roots.push(node)
    }
  }
  return roots
}

interface FormState {
  parent: number | null
  code: string
  nameEn: string
  nameBn: string
}

function emptyForm(parent: number | null): FormState {
  return { parent, code: '', nameEn: '', nameBn: '' }
}

export function CategoryTreePage() {
  const { t } = useTranslation()
  const [categories, setCategories] = useState<Category[] | null>(null)
  const [expanded, setExpanded] = useState<Set<number>>(new Set())
  const [editing, setEditing] = useState<Category | null>(null)
  const [form, setForm] = useState<FormState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function reload() {
    setCategories(await listCategories())
  }

  useEffect(() => {
    void reload()
  }, [])

  function toggle(id: number) {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function startAddRoot() {
    setEditing(null)
    setForm(emptyForm(null))
    setError(null)
  }

  function startAddChild(parent: Category) {
    setEditing(null)
    setForm(emptyForm(parent.id))
    setError(null)
    setExpanded((prev) => new Set(prev).add(parent.id))
  }

  function startRename(category: Category) {
    setEditing(category)
    setForm({
      parent: category.parent,
      code: category.code,
      nameEn: category.name_i18n.en,
      nameBn: category.name_i18n.bn ?? '',
    })
    setError(null)
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!form) return
    setSaving(true)
    setError(null)
    const name_i18n = form.nameBn ? { en: form.nameEn, bn: form.nameBn } : { en: form.nameEn }
    try {
      if (editing) {
        await updateCategory(editing.id, { code: form.code, name_i18n, parent: form.parent })
      } else {
        await createCategory({ code: form.code, name_i18n, parent: form.parent })
      }
      setForm(null)
      setEditing(null)
      await reload()
    } catch (err) {
      if (err instanceof ApiError && err.detail && typeof err.detail === 'object') {
        const detail = err.detail as Record<string, string[] | string>
        const firstKey = Object.keys(detail)[0]
        const message = firstKey ? ([] as string[]).concat(detail[firstKey]).join(' ') : null
        setError(message ?? t('catalog.categories.saveError'))
      } else {
        setError(t('catalog.categories.saveError'))
      }
    } finally {
      setSaving(false)
    }
  }

  async function handleDeactivate(category: Category) {
    if (!window.confirm(t('catalog.categories.confirmDeactivate', { name: category.name }))) return
    await deleteCategory(category.id)
    await reload()
  }

  function renderNode(node: TreeNode, depth: number) {
    const hasChildren = node.children.length > 0
    const isOpen = expanded.has(node.id)
    return (
      <div className="tree-node" key={node.id}>
        <div className="tree-row">
          {hasChildren ? (
            <button
              type="button"
              className={`tree-toggle${isOpen ? ' open' : ''}`}
              onClick={() => toggle(node.id)}
              aria-label={t('catalog.categories.toggle')}
            >
              <svg viewBox="0 0 10 10">
                <path d="M3 1l4 4-4 4" stroke="currentColor" fill="none" strokeWidth={1.6} />
              </svg>
            </button>
          ) : (
            <span className="tree-spacer" />
          )}
          <span className="tree-name">
            {node.name}
            <span className="tree-code">{node.code}</span>
            {!node.is_active && <span className="tag tag-danger" style={{ marginLeft: 6 }}>{t('common.inactive')}</span>}
          </span>
          <span className="tree-actions">
            <button type="button" className="icon-btn" title={t('catalog.categories.addChild')} onClick={() => startAddChild(node)}>
              <svg viewBox="0 0 16 16"><path d="M8 2v12M2 8h12" /></svg>
            </button>
            <button type="button" className="icon-btn" title={t('catalog.categories.rename')} onClick={() => startRename(node)}>
              <svg viewBox="0 0 16 16"><path d="M3 13l1-4 8-8 3 3-8 8-4 1z" /></svg>
            </button>
            {node.is_active && (
              <button type="button" className="icon-btn" title={t('common.deactivate')} onClick={() => void handleDeactivate(node)}>
                <svg viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8" /></svg>
              </button>
            )}
          </span>
        </div>
        {hasChildren && isOpen && (
          <div className="tree-children">
            {node.children.map((child) => renderNode(child, depth + 1))}
          </div>
        )}
      </div>
    )
  }

  const tree = categories ? buildTree(categories) : []

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('catalog.categories.title')}</h1>
          <p>{t('catalog.categories.subtitle')}</p>
        </div>
        <div className="filters">
          <button type="button" className="btn" onClick={startAddRoot}>
            {t('catalog.categories.addRoot')}
          </button>
        </div>
      </div>

      <div className="card">
        <div className="card-body">
          {categories === null ? (
            <div className="empty-state">{t('common.loading')}</div>
          ) : tree.length === 0 ? (
            <div className="empty-state">{t('catalog.categories.empty')}</div>
          ) : (
            <div className="tree">{tree.map((node) => renderNode(node, 0))}</div>
          )}
        </div>
      </div>

      {form && (
        <div className="modal-backdrop" onClick={() => setForm(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <form onSubmit={handleSubmit}>
              <div className="modal-head">
                <h2>
                  {editing
                    ? t('catalog.categories.rename')
                    : form.parent === null
                      ? t('catalog.categories.addRoot')
                      : t('catalog.categories.addChild')}
                </h2>
              </div>
              <div className="modal-body">
                {error && <div className="field-error" style={{ marginBottom: 12 }}>{error}</div>}
                <div className="field">
                  <label htmlFor="cat-code">{t('catalog.categories.code')}</label>
                  <input
                    id="cat-code"
                    value={form.code}
                    onChange={(e) => setForm({ ...form, code: e.target.value })}
                    required
                  />
                </div>
                <div className="field-row">
                  <div className="field">
                    <label htmlFor="cat-name-en">{t('catalog.categories.nameEn')}</label>
                    <input
                      id="cat-name-en"
                      value={form.nameEn}
                      onChange={(e) => setForm({ ...form, nameEn: e.target.value })}
                      required
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="cat-name-bn">{t('catalog.categories.nameBn')}</label>
                    <input
                      id="cat-name-bn"
                      value={form.nameBn}
                      onChange={(e) => setForm({ ...form, nameBn: e.target.value })}
                    />
                  </div>
                </div>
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
