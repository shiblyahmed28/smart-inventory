import { useTranslation } from 'react-i18next'
import { useSession } from '../../app/SessionContext'

export function DashboardPlaceholder() {
  const { t } = useTranslation()
  const { session } = useSession()

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{t('dashboard.title')}</h1>
          <p>
            {t('dashboard.signedInAs')}: {session?.user.username}
          </p>
        </div>
      </div>
      <div className="placeholder-note">{t('dashboard.placeholder')}</div>
    </>
  )
}
