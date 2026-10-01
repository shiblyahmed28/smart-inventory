# Integration Architecture

External systems initially provide item/master-data information through REST API.

The integration layer owns:
- external system configuration
- credentials/secrets
- identifier mapping
- import jobs
- sync status
- validation/error reporting

Do not let external integrations directly mutate core inventory without passing through the same domain services used internally.
