# Phase 0 log

Notes on what was surprising while building Phase 0, kept per PHASE-0.md's
"Notes for future sessions" — read this before Phase 5.

## WeasyPrint no longer needs Pango/Cairo/GDK-Pixbuf (P0.10)

CLAUDE.md's working assumption going in was "WeasyPrint goes through Pango
and handles \[Bengali shaping\] properly only with a Bengali-capable font
embedded" — true of older WeasyPrint, but as of the v53 rewrite (we're on
69.0) it's pure Python: `fonttools` + `pydyf` + `Pillow`, installable from a
wheel with no system libraries at all. `pip install weasyprint` was
sufficient; Bengali conjuncts (ক্ষ, ঞ্জ, র‍্য) rendered as correctly joined
glyphs with zero extra system setup. The only system package this project
actually needed was `poppler-utils`, and only for `pdftoppm` to convert the
smoke-test PDF to PNG for visual inspection — not for PDF generation itself.

## `changeOrigin: true` breaks Django's CSRF Origin check (P0.9)

The Vite dev proxy (`/api` → `localhost:8000`) rewrites the `Host` header to
match the backend when `changeOrigin: true`. Django's CSRF middleware checks
the browser's real `Origin` header against `request.get_host()` — which, on
the backend, now reads `localhost:8000` — so `http://localhost:8400` (the
real browser origin) never matches and every unsafe request gets a 403
("Origin checking failed") *even with a correct CSRF token*. Fixed by adding
`CSRF_TRUSTED_ORIGINS = [env("FRONTEND_URL")]`. Easy to lose an hour to this
since the error message talks about Origin, not the token, and the token
handling (cookie read, header set) all looks correct when it happens.

## DRF's `SessionAuthentication` doesn't protect anonymous requests

`rest_framework.authentication.SessionAuthentication.enforce_csrf()` is only
called when `authenticate()` finds an already-logged-in session user. A
login POST is anonymous by definition, so simply listing
`SessionAuthentication` in `authentication_classes` does **not** CSRF-protect
the login endpoint — DRF also wraps every view in `csrf_exempt` at the
`as_view()` level, so even decorating the view with Django's own
`csrf_protect` has no effect (the middleware sees the outer exemption first).
The fix used here: call `SessionAuthentication().enforce_csrf(request)`
explicitly at the top of `LoginView.post()`, which runs Django's real CSRF
check regardless of whether a user is already authenticated.

## Custom `AUTH_USER_MODEL` needs a permissions backend, not just the M2M

CLAUDE.md §5 grants permissions through `Role.permissions` (an M2M to
`auth.Permission`), assigned to users via `UserRole` — but Django's default
`ModelBackend` only ever looks at a user's *own* `user_permissions` and
group permissions. It has no idea `Role`/`UserRole` exist. Without a custom
auth backend, `user.has_perm("core.view_all_warehouses")` would never return
True for a role-granted permission, silently breaking the sentinel bypass in
`accessible_warehouse_ids()` and every `manage_warehouses`-gated view.
Added `apps/accounts/backends.py::RolePermissionsBackend` (aggregates
permissions across a user's roles) alongside the default `ModelBackend` in
`AUTHENTICATION_BACKENDS`. Superuser bypass still comes free from
`ModelBackend` itself.

## `auth.0001_initial` had already run before the `AUTH_USER_MODEL` swap

P0.1's `make migrate` applied Django's built-in `auth` app migrations
(creating a real `auth_user` table) before P0.3 swapped `AUTH_USER_MODEL` to
`accounts.User`. P0.3's own instructions anticipate exactly this — "if any
migrations have been applied against the default auth.User, tell me and stop
— we will drop the database volume and start clean." Did exactly that
(`docker compose down -v`) rather than trying to migrate around it; cost
nothing since no real data existed yet. Lesson for later phases: don't run
`make migrate` speculatively before a schema decision (like `AUTH_USER_MODEL`
or a swappable model) is actually final.

## Google Fonts serves the same static file for multiple weights

Self-hosting `Noto Sans Bengali` (P0.9/P0.10): Google's CSS2 API returns
identical WOFF2 URLs for the 400/500/600/700 weight requests of that
particular family/subset — it isn't a variable font at this delivery, it's
one static "Regular" file reused across all four `font-weight` declarations.
Not a bug in our pipeline; just don't expect distinct visual boldness from
the different weight values for this specific font until Google (or a
manually-sourced variable font) actually ships one.

## pytest exits 5 on an empty test suite

`pytest`'s exit code 5 means "no tests collected," and `make` treats any
non-zero exit as failure — so a fresh clone's first `make test` (before
P0.2 adds any tests) fails even though nothing is actually wrong. `make test`
tolerates exit codes 0 and 5 explicitly rather than pulling in an extra
plugin (`pytest-custom_exit_code`) for a one-line problem.
