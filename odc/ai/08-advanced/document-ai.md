# Document AI / OCR

Support invoice, purchase order, delivery challan, goods-received note, requisition and warranty documents.

Pipeline: file intake → malware/type/size validation → OCR → field extraction → confidence/validation → human review → normal inventory workflow.

Low-confidence or ambiguous extraction becomes a draft; it must not post inventory automatically. Preserve source document references and audit history.
