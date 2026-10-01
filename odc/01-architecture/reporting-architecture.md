# Reporting Architecture

Dashboard and report queries use the same effective authorization/scope context as operational APIs.

Report definitions use whitelisted datasets and fields.

Exports:
- Web table
- PDF
- XLSX
- CSV

Large jobs may be executed asynchronously by Celery and attached to a report-execution record.
