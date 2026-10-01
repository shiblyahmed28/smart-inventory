# Django Structure

Use domain-oriented apps/modules. Prefer a predictable layout inside each app:

```text
app/
  models.py
  selectors.py
  services.py
  serializers.py
  views.py
  urls.py
  permissions.py
  admin.py
  tests/
```

Large apps may split these into packages. Keep business rules in services/domain code, not in API views.
