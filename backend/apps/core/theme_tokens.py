# Canonical default token values per theme (CLAUDE.md §11). Backend needs
# these to WCAG-check a user's *effective* colours when they override only
# some tokens (e.g. only --ink) and the rest still come from their theme.
# These must match frontend/src/theme/tokens.css exactly (P0.9) — light,
# dark and spectrum are copied verbatim from docs/reference/inv-mockup.html
# (mockup's [data-theme="classic"] == our "spectrum").

THEME_TOKENS = {
    "light": {"bg": "#F4F6F8", "surface": "#FFFFFF", "ink": "#0C1017", "body": "#1D2530"},
    "dark": {"bg": "#0E1218", "surface": "#161D27", "ink": "#EEF2F7", "body": "#C3CCD8"},
    "spectrum": {"bg": "#EDF1F5", "surface": "#FFFFFF", "ink": "#161B29", "body": "#36435A"},
    "default": {"bg": "#F1F4F3", "surface": "#FFFFFF", "ink": "#111827", "body": "#334155"},
}

OVERRIDABLE_TOKENS = {"--accent", "--bg", "--surface", "--ink", "--body"}
