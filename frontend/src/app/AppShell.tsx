import { useState } from 'react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink } from 'react-router-dom'
import type { Theme } from '../api/auth'
import { useSession } from './SessionContext'

function NavLinkItem({ to, d, label }: { to: string; d: string; label: string }) {
  return (
    <li>
      <NavLink to={to} className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
        <NavIcon d={d} />
        <span className="nav-text">{label}</span>
      </NavLink>
    </li>
  )
}

const THEME_OPTIONS: Theme[] = ['light', 'dark', 'spectrum', 'default']

function NavIcon({ d }: { d: string }) {
  return (
    <svg className="nav-icon" viewBox="0 0 20 20" aria-hidden="true">
      <path d={d} />
    </svg>
  )
}

export function AppShell({ children }: { children: ReactNode }) {
  const { t, i18n } = useTranslation()
  const { session, updatePreferences, logout } = useSession()
  const [railOpen, setRailOpen] = useState(false)

  const currentTheme = session?.preferences.theme ?? 'spectrum'
  const currentLang = i18n.language === 'en' ? 'en' : 'bn'

  return (
    <div className="shell">
      {/* ============ SIDEBAR ============ */}
      <aside className={`rail${railOpen ? ' open' : ''}`} id="rail">
        <div className="rail-inner">
          <div className="brand">
            <div className="brand-mark">S</div>
            <div className="brand-text">
              <b>{t('brand.title')}</b>
              <span>{t('brand.org')}</span>
            </div>
          </div>

          <div className="nav-group">
            <span className="nav-group-label">{t('nav.operations')}</span>
            <ul className="nav-list">
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M2 3h2.2l1.6 8.4a1.6 1.6 0 0 0 1.6 1.3h6.4a1.6 1.6 0 0 0 1.6-1.3L17 6H5.3" />
                  <span className="nav-text">{t('nav.consumer')}</span>
                </a>
              </li>
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M4 10.5 8 14.5 16 5.5" />
                  <span className="nav-text">{t('nav.pendingApproval')}</span>
                </a>
              </li>
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M10 2.6 17 6.3v7.4L10 17.4 3 13.7V6.3z" />
                  <span className="nav-text">{t('nav.storeKeeping')}</span>
                </a>
              </li>
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M4 7h11l-3-3M16 13H5l3 3" />
                  <span className="nav-text">{t('nav.transfer')}</span>
                </a>
              </li>
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M3 6h14M3 10h14M3 14h14" />
                  <span className="nav-text">{t('nav.stockManagement')}</span>
                </a>
              </li>
            </ul>
          </div>

          <div className="nav-group">
            <span className="nav-group-label">{t('nav.catalog')}</span>
            <ul className="nav-list">
              <NavLinkItem
                to="/catalog/items"
                d="M4 5h12M4 10h12M4 15h8"
                label={t('nav.catalogItems')}
              />
              <NavLinkItem
                to="/catalog/categories"
                d="M3.2 3.2h6v6h-6zM10.8 3.2h6v6h-6zM3.2 10.8h6v6h-6z"
                label={t('nav.catalogCategories')}
              />
              <NavLinkItem to="/catalog/uoms" d="M4 15V5M4 5l3 3M4 5 1 8M14 5v10M14 15l-3-3M14 15l3-3" label={t('nav.catalogUoms')} />
              <NavLinkItem
                to="/catalog/custom-fields"
                d="M4.6 10h.01M10 10h.01M15.4 10h.01"
                label={t('nav.catalogCustomFields')}
              />
              <NavLinkItem to="/catalog/labels" d="M4 4h8l4 4v8H4z M12 4v4h4" label={t('nav.catalogLabels')} />
              <NavLinkItem to="/catalog/import" d="M10 3v9M6.5 8.5 10 12l3.5-3.5M4 15h12" label={t('nav.catalogImport')} />
            </ul>
          </div>

          <div className="nav-group">
            <span className="nav-group-label">{t('nav.control')}</span>
            <ul className="nav-list">
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M7 3.5h6M6 4.5H4.6v13h10.8v-13H14" />
                  <span className="nav-text">{t('nav.physicalInventory')}</span>
                </a>
              </li>
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M8 5 3.6 9.4 8 13.8" />
                  <span className="nav-text">{t('nav.return')}</span>
                </a>
              </li>
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M4.6 10h.01M10 10h.01M15.4 10h.01" />
                  <span className="nav-text">{t('nav.others')}</span>
                </a>
              </li>
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M5 3h7l3.4 3.4V17H5z" />
                  <span className="nav-text">{t('nav.reports')}</span>
                </a>
              </li>
            </ul>
          </div>

          <div className="nav-group">
            <span className="nav-group-label">{t('nav.administration')}</span>
            <ul className="nav-list">
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M10 2.4v2M10 15.6v2M17.6 10h-2M4.4 10h-2" />
                  <span className="nav-text">{t('nav.settings')}</span>
                </a>
              </li>
              <li>
                <a className="nav-item" href="#">
                  <NavIcon d="M3.4 7.6 4.6 3.4h10.8l1.2 4.2" />
                  <span className="nav-text">{t('nav.stores')}</span>
                </a>
              </li>
              <li>
                <a className="nav-item active" href="#" aria-current="page">
                  <NavIcon d="M3.2 3.2h6v6h-6zM10.8 3.2h6v6h-6zM3.2 10.8h6v6h-6zM10.8 10.8h6v6h-6z" />
                  <span className="nav-text">{t('nav.adminDashboard')}</span>
                </a>
              </li>
            </ul>
          </div>
        </div>
      </aside>

      {/* ============ HEADER ============ */}
      <header className="head">
        <button
          className="hbtn rail-toggle"
          type="button"
          aria-label={t('header.toggleNav')}
          onClick={() => setRailOpen((open) => !open)}
        >
          <svg viewBox="0 0 20 20">
            <path d="M3 6h14M3 10h14M3 14h14" />
          </svg>
        </button>
        <div className="org">
          <span>{t('header.orgName')}</span>
          <small>{t('header.orgSub')}</small>
        </div>
        <div className="search">
          <svg viewBox="0 0 20 20">
            <circle cx="9" cy="9" r="5.4" />
            <path d="m13.2 13.2 3.4 3.4" />
          </svg>
          <input type="search" placeholder={t('header.searchPlaceholder')} aria-label={t('header.searchPlaceholder')} />
        </div>
        <button
          className="hbtn"
          type="button"
          onClick={() => updatePreferences({ language: currentLang === 'en' ? 'bn' : 'en' })}
        >
          <svg viewBox="0 0 20 20">
            <circle cx="10" cy="10" r="7.2" />
            <path d="M2.8 10h14.4M10 2.8c3.4 3.8 3.4 10.6 0 14.4-3.4-3.8-3.4-10.6 0-14.4" />
          </svg>
          <span className="lang-text">
            {currentLang === 'en' ? t('common.bengaliName') : t('common.englishName')}
          </span>
        </button>
        <button className="hbtn bell" type="button" aria-label={t('header.notifications')}>
          <svg viewBox="0 0 20 20">
            <path d="M10 3a4.6 4.6 0 0 0-4.6 4.6c0 4.2-1.6 5.4-1.6 5.4h12.4s-1.6-1.2-1.6-5.4A4.6 4.6 0 0 0 10 3z" />
            <path d="M8.4 16a1.8 1.8 0 0 0 3.2 0" />
          </svg>
          <span className="pip"></span>
        </button>
        <div className="who">
          <div className="avatar">{session?.user.username.slice(0, 1).toUpperCase()}</div>
          <div>
            <b>{session?.user.username}</b>
            <span>{session?.user.designation || session?.roles.join(', ')}</span>
          </div>
        </div>
        <button className="hbtn" type="button" onClick={() => void logout()}>
          {t('auth.logoutButton')}
        </button>
      </header>

      <main className="main">{children}</main>

      {/* ============ FOOTER + THEME SWITCHER ============ */}
      <footer className="foot">
        <span>
          {t('footer.poweredBy')} <a href="#">{t('footer.brand')}</a>
        </span>
        <div className="switch">
          <span className="switch-label">{t('footer.themeLabel')}</span>
          <div className="switch-group" role="group" aria-label={t('footer.themeLabel')}>
            {THEME_OPTIONS.map((theme) => (
              <button
                key={theme}
                className="switch-btn"
                type="button"
                aria-pressed={currentTheme === theme}
                onClick={() => updatePreferences({ theme })}
              >
                {t(`theme.${theme}`)}
              </button>
            ))}
          </div>
        </div>
      </footer>
    </div>
  )
}
