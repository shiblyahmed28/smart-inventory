# React Architecture

Use feature-oriented structure:

```text
src/
  app/
  core/
    api/
    auth/
    permissions/
    i18n/
    theme/
    notifications/
  features/
  shared/
```

Keep server state management consistent. Business validation remains on the backend.
Use reusable tables/forms/dialogs rather than duplicating CRUD patterns.
