import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import {
  fetchCsrf,
  fetchMe,
  login as apiLogin,
  logout as apiLogout,
  updatePreferences as apiUpdatePreferences,
} from '../api/auth'
import type { MePayload, Preferences } from '../api/auth'
import { applyPreferences } from '../theme/applyTheme'

interface SessionContextValue {
  session: MePayload | null
  loading: boolean
  login: (username: string, password: string) => Promise<void>
  logout: () => Promise<void>
  updatePreferences: (patch: Partial<Preferences>) => Promise<void>
}

const SessionContext = createContext<SessionContextValue | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<MePayload | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    async function boot() {
      try {
        await fetchCsrf()
        const me = await fetchMe()
        if (cancelled) return
        applyPreferences(me.preferences)
        setSession(me)
      } catch {
        // not authenticated yet — login page will handle it
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void boot()
    return () => {
      cancelled = true
    }
  }, [])

  const value = useMemo<SessionContextValue>(
    () => ({
      session,
      loading,
      async login(username, password) {
        const me = await apiLogin(username, password)
        applyPreferences(me.preferences)
        setSession(me)
      },
      async logout() {
        await apiLogout()
        setSession(null)
      },
      async updatePreferences(patch) {
        const preferences = await apiUpdatePreferences(patch)
        applyPreferences(preferences)
        setSession((prev) => (prev ? { ...prev, preferences } : prev))
      },
    }),
    [session, loading],
  )

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export function useSession(): SessionContextValue {
  const ctx = useContext(SessionContext)
  if (!ctx) throw new Error('useSession must be used within a SessionProvider')
  return ctx
}
