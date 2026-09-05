import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './app/AppShell'
import { SessionProvider, useSession } from './app/SessionContext'
import { DashboardPlaceholder } from './features/dashboard/DashboardPlaceholder'
import { LoginPage } from './features/auth/LoginPage'
import { BulkImportPage } from './features/catalog/BulkImportPage'
import { CategoryTreePage } from './features/catalog/CategoryTreePage'
import { CustomFieldDefinitionsPage } from './features/catalog/CustomFieldDefinitionsPage'
import { ItemFormPage } from './features/catalog/ItemFormPage'
import { ItemListPage } from './features/catalog/ItemListPage'
import { LabelPrintingPage } from './features/catalog/LabelPrintingPage'
import { UomSettingsPage } from './features/catalog/UomSettingsPage'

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
        <Route path="/catalog/categories" element={<CategoryTreePage />} />
        <Route path="/catalog/uoms" element={<UomSettingsPage />} />
        <Route path="/catalog/custom-fields" element={<CustomFieldDefinitionsPage />} />
        <Route path="/catalog/items" element={<ItemListPage />} />
        <Route path="/catalog/items/:id" element={<ItemFormPage />} />
        <Route path="/catalog/labels" element={<LabelPrintingPage />} />
        <Route path="/catalog/import" element={<BulkImportPage />} />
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
