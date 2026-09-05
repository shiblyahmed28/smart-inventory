import i18n from '../i18n'
import type { Preferences } from '../api/auth'

const OVERRIDABLE_TOKENS = ['--accent', '--bg', '--surface', '--ink', '--body']

export function applyPreferences(pref: Preferences): void {
  const root = document.documentElement
  root.dataset.theme = pref.theme
  root.lang = pref.language

  try {
    document.cookie = `sims-theme=${encodeURIComponent(pref.theme)}; path=/; max-age=31536000; SameSite=Lax`
  } catch {
    // cookies disabled — falls back to server-applied default on next load
  }

  for (const token of OVERRIDABLE_TOKENS) {
    root.style.removeProperty(token)
  }
  for (const [token, value] of Object.entries(pref.color_overrides ?? {})) {
    if (OVERRIDABLE_TOKENS.includes(token)) {
      root.style.setProperty(token, value)
    }
  }

  void i18n.changeLanguage(pref.language)
}
