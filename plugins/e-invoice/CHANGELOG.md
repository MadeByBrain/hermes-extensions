# Changelog: e-invoice

## 1.0.0 (2026-12-28)

- Tools `einvoice_read`, `einvoice_check`, `einvoice_create`, `einvoice_view`.
- Reads UBL 2.1 Invoice and CreditNote, UN/CEFACT CII D16B and PDFs with embedded XML (ZUGFeRD 2 / Factur-X). ZUGFeRD 1.0 is recognized and reported as outdated.
- Checks EN 16931 rules (BR, BR-CO, BR-DEC, VAT category rules), XRechnung BR-DE rules and plausibility notes.
- Creates XRechnung 3.0 and plain EN 16931 invoices, credit notes and corrected invoices in UBL and CII, with transfer, direct debit, card or cash. Calculates all sums, reads the result back and checks it before writing.
- `hermes e-invoice read|check|view|create`, slash command `/e-invoice`, skill `e-invoice:handle-invoice`.
- Measured against the KoSIT validator 1.6.3 (XRechnung configuration 3.0.2): see README, section Tested.
