import { apiFetch } from './client'

export type Theme = 'spectrum' | 'light' | 'dark' | 'default'
export type Language = 'en' | 'bn'

export interface Preferences {
  language: Language
  theme: Theme
  color_overrides: Record<string, string>
  use_bengali_numerals: boolean
}

export interface MePayload {
  user: {
    id: number
    username: string
    email: string
    employee_id: string | null
    designation: string
    phone: string
    is_superuser: boolean
  }
  roles: string[]
  permissions: string[]
  accessible_warehouse_ids: number[] | 'ALL'
  preferences: Preferences
}

export function fetchCsrf(): Promise<{ detail: string }> {
  return apiFetch('/api/auth/csrf/')
}

export function login(username: string, password: string): Promise<MePayload> {
  return apiFetch('/api/auth/login/', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })
}

export function logout(): Promise<void> {
  return apiFetch('/api/auth/logout/', { method: 'POST' })
}

export function fetchMe(): Promise<MePayload> {
  return apiFetch('/api/auth/me/')
}

export function updatePreferences(patch: Partial<Preferences>): Promise<Preferences> {
  return apiFetch('/api/auth/preferences/', {
    method: 'PATCH',
    body: JSON.stringify(patch),
  })
}
