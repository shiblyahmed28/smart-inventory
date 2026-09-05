import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { UoM, UomCategory } from '../../api/catalog'
import { listUoms } from '../../api/catalog'

const CATEGORY_ORDER: UomCategory[] = ['COUNT', 'WEIGHT', 'VOLUME', 'LENGTH', 'AREA']

export function UomSettingsPage() {
  const { t } = useTranslation()
  const [uoms, setUoms] = useState<UoM[] | null>(null)

  useEffect(() => {
    void listUoms().then(setUoms)
  }, [])

  const grouped = CATEGORY_ORDER.map((category) => ({
    category,
    units: (uoms ?? []).filter((u) => u.category === category),
  })).filter((group) => group.units.length > 0)

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('catalog.uoms.title')}</h1>
          <p>{t('catalog.uoms.subtitle')}</p>
        </div>
      </div>

      {uoms === null ? (
        <div className="card"><div className="card-body empty-state">{t('common.loading')}</div></div>
      ) : (
        grouped.map(({ category, units }) => (
          <div className="card" key={category}>
            <div className="card-head">
              <h2>{t(`catalog.uoms.category.${category}`)}</h2>
            </div>
            <div className="card-body">
              <div className="tbl-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>{t('catalog.uoms.code')}</th>
                      <th>{t('catalog.uoms.name')}</th>
                      <th className="r">{t('catalog.uoms.ratioToBase')}</th>
                      <th>{t('catalog.uoms.base')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {units.map((uom) => (
                      <tr key={uom.id}>
                        <td className="cell-mono">{uom.code}</td>
                        <td>{uom.name}</td>
                        <td className="cell-num">{uom.ratio_to_base}</td>
                        <td>{uom.is_base_for_category && <span className="tag tag-accent">{t('catalog.uoms.base')}</span>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        ))
      )}
    </>
  )
}
