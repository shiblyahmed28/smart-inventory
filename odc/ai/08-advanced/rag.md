# Permission-Aware RAG

Use RAG for organization SOPs, inventory policy, procurement procedures, item manuals and other approved documents.

Pipeline: ingest → parse → chunk → embed/index → permission-aware retrieve → cite source → generate answer.

Every chunk must retain document, organization, warehouse/scope and access metadata. Retrieval must filter before model context construction. Answers should cite the source document/page when available.
