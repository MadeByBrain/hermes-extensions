---
name: handle-invoice
description: "E-invoice (XRechnung, ZUGFeRD, Factur-X) to read, check or create? Before web_search, use tool_search for the einvoice tools."
---

Use the e-invoice tools when the user sends or asks for an XRechnung, a ZUGFeRD or Factur-X PDF, a UBL or CII XML invoice, or wants to create one. If `einvoice_read` is not in your tool list, call `tool_search` with "einvoice" and then `tool_call`.

1. **A file arrives** (.xml or .pdf): call `einvoice_read` first and tell the user the summary in plain words (who, what, how much, due date). A PDF with `no_embedded_xml` is an ordinary PDF, not an e-invoice. Say so and ask for an XRechnung or ZUGFeRD file.
2. **Is it valid?** Call `einvoice_check`. Report errors first, in plain language, with the fix hint. Say that the plugin check is not the official validator: for a binding answer the KoSIT validator is the reference. Warnings and notes are advice, not errors.
3. **Show it**: call `einvoice_view` and give the user the HTML path.
4. **Create one**: collect the data from the user, then call `einvoice_create`. Never invent a tax number, VAT id, IBAN or Leitweg-ID. If the tool answers `missing_fields`, ask the user for exactly the listed items. Amounts are net; the tool calculates all sums. Tell the user the file path and the totals, and say that the file should be validated with the official KoSIT validator before it is sent.
5. Legal questions (deadlines, who must issue e-invoices, VAT treatment) are not answered by the tools. Name the source (for Germany sections 14 (2) and 27 (38) UStG) and send the user to their tax advisor.

Auf Deutsch: Bei jeder XRechnung oder ZUGFeRD-Datei zuerst `einvoice_read`, dann `einvoice_check`. Fehlende Steuernummern, USt-IdNr., IBAN oder Leitweg-IDs nie erfinden, sondern beim Nutzer erfragen. Das Plugin ersetzt weder den amtlichen Prüfer noch die Steuerberatung.
