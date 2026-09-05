import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './app/AppShell'
import { SessionProvider, useSession } from './app/SessionContext'
import { DashboardPlaceholder } from './features/dashboard/DashboardPlaceholder'
import { LoginPage } from './features/auth/LoginPage'

function Gate() {
  const { session, loading } = useSession()

  if (loading) return null

  if (!session) {
    return (
      <Routes>
        <Route path="*" element={<LoginPage />} />
      </Routes>
    )
  }

  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<DashboardPlaceholder />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  )
}

function App() {
  return (
    <SessionProvider>
      <Gate />
    </SessionProvider>
  )
}

export default App
