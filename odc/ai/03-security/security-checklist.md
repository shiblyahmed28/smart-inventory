# AI Security Checklist

## Authorization
- [ ] Every AI endpoint requires authentication.
- [ ] Organization scope is enforced server-side.
- [ ] Warehouse scope is enforced server-side.
- [ ] Tool permissions are checked server-side.
- [ ] Cross-warehouse leakage tests exist.

## LLM safety
- [ ] No direct DB/ORM access from model-generated content.
- [ ] Tool names are allow-listed.
- [ ] Tool arguments are schema-validated.
- [ ] Prompt/tool injection defenses are tested.
- [ ] Model output is treated as untrusted data.
- [ ] Secrets are never included in prompts or responses.

## Application security
- [ ] CSRF/CORS/session behavior follows existing application controls.
- [ ] Rate limits exist for expensive AI endpoints.
- [ ] Timeouts and provider failures are bounded.
- [ ] Audit/usage metadata cannot be forged by the client.

## Data handling
- [ ] External provider receives minimum necessary data.
- [ ] Retention is documented.
- [ ] Logs do not contain API keys/passwords.
- [ ] User-facing links respect authorization.

## Regression
- [ ] AI disabled mode leaves normal inventory functions usable.
- [ ] Existing inventory posting invariants still pass.
