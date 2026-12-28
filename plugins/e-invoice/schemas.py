"""Tool schemas for the e-invoice plugin. The first sentence of each description is what the model sees in Tool Search."""
from __future__ import annotations

PATH_PROP = {"type": "string", "description": "Path of a .xml (XRechnung, UBL, CII) or .pdf (ZUGFeRD / Factur-X) file."}
XML_PROP = {"type": "string", "description": "The XML text itself, instead of a path (only XML, not PDF)."}

READ = {
    "name": "einvoice_read",
    "description": ("E-invoice: read an XRechnung, ZUGFeRD or Factur-X file. Reads UBL 2.1 Invoice and CreditNote, UN/CEFACT CII D16B XML and PDFs with an embedded invoice, "
                    "and returns the normalized data (seller, buyer, lines, VAT, totals, payment) with a short plain-language summary. Use it first when the user "
                    "sends an e-invoice they cannot read. A PDF without embedded XML is reported as 'not an e-invoice'."),
    "parameters": {"type": "object", "properties": {"path": PATH_PROP, "xml": XML_PROP}, "required": []},
}

CHECK = {
    "name": "einvoice_check",
    "description": ("E-invoice: check an XRechnung or ZUGFeRD against EN 16931. Returns findings with rule id, severity, plain-language message, the affected field and a fix hint: "
                    "mandatory fields, calculation rules, VAT category rules and, for an XRechnung, the German BR-DE rules, plus plausibility notes (IBAN checksum, VAT id format). "
                    "It is not the official validator: it does not validate the XML schema, Peppol rules or full code lists."),
    "parameters": {"type": "object", "properties": {"path": PATH_PROP, "xml": XML_PROP}, "required": []},
}

CREATE = {
    "name": "einvoice_create",
    "description": ("E-invoice: create an XRechnung or EN 16931 XML file. Builds a valid XRechnung 3.0 or plain EN 16931 invoice or credit note (UBL or CII) from structured data, "
                    "calculates all sums itself and checks the result before saving. It never invents tax numbers, VAT ids, IBANs or Leitweg-IDs: when something is missing it "
                    "returns the list of missing items so you can ask the user. Never overwrites a file."),
    "parameters": {
        "type": "object",
        "properties": {
            "invoice": {
                "type": "object",
                "description": "The invoice data. Amounts are net (without VAT). All sums are calculated by the tool.",
                "properties": {
                    "format": {"type": "string", "enum": ["xrechnung-ubl", "xrechnung-cii", "en16931-ubl", "en16931-cii"], "description": "Default xrechnung-ubl."},
                    "type": {"type": "string", "enum": ["invoice", "credit_note", "corrected", "partial", "prepayment"], "description": "Default invoice. A credit note lists positive amounts."},
                    "number": {"type": "string"}, "issue_date": {"type": "string", "description": "YYYY-MM-DD"}, "due_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "currency": {"type": "string", "description": "ISO code, default EUR."},
                    "buyer_reference": {"type": "string", "description": "Leitweg-ID for public buyers, otherwise a reference the buyer gave. Required for XRechnung."},
                    "order_reference": {"type": "string"}, "contract_reference": {"type": "string"}, "project_reference": {"type": "string"}, "note": {"type": "string"},
                    "period": {"type": "object", "properties": {"start": {"type": "string"}, "end": {"type": "string"}}, "description": "Service period of the whole invoice."},
                    "delivery": {"type": "object", "properties": {"date": {"type": "string"}, "name": {"type": "string"}, "address": {"type": "object"}}},
                    "preceding_invoice": {"type": "object", "properties": {"number": {"type": "string"}, "date": {"type": "string"}}, "description": "Required for type corrected; recommended for a credit note."},
                    "seller": {"type": "object", "description": "name, street, postcode, city, country (2 letters), vat_id, tax_number, contact_name, phone, email, endpoint_id, endpoint_scheme, legal_id. Missing values come from the plugin setting 'seller'."},
                    "buyer": {"type": "object", "description": "name, street, postcode, city, country (2 letters), vat_id, email, endpoint_id, endpoint_scheme, legal_id."},
                    "lines": {"type": "array", "description": "Each line: name, quantity, unit (piece, hour, day, month, kg, ... or a UN/ECE code), unit_price (net), vat_category (S, Z, E, AE, K, G, O) and vat_rate (19, 7, ...), optional description, discount_percent or discount_amount, period_start, period_end, id.",
                              "items": {"type": "object"}},
                    "allowances": {"type": "array", "items": {"type": "object"}, "description": "Document level discounts: amount or percent, reason, vat_category, vat_rate."},
                    "charges": {"type": "array", "items": {"type": "object"}, "description": "Document level surcharges, same fields as allowances."},
                    "payment": {"type": "object", "description": "Transfer: iban, bic, account_name (means_code 58 is the default). Direct debit: means_code 59 with mandate_reference, creditor_id, debtor_iban. Card: means_code 48, 54 or 55 with card_last_digits, card_holder. Always possible: reference, terms (free text), skonto {days, percent}."},
                    "prepaid_amount": {"type": "number"},
                    "small_business": {"type": "boolean", "description": "True for a small business under section 19 UStG: lines use category E and the standard exemption text."},
                    "vat_exemption_reasons": {"type": "object", "description": "Text per VAT category, for example {\"E\": \"...\"}. Needed for category E unless small_business is true."},
                    "file_name": {"type": "string", "description": "Optional file name stem."},
                },
            },
        },
        "required": ["invoice"],
    },
}

VIEW = {
    "name": "einvoice_view",
    "description": ("E-invoice: make a readable HTML page from an e-invoice. Writes one self-contained HTML file (no scripts, no external resources, printable) with "
                    "parties, lines, VAT, totals, payment data and the check result, and returns its path. Use it when the user wants to see or print an XRechnung."),
    "parameters": {"type": "object", "properties": {"path": PATH_PROP, "xml": XML_PROP}, "required": []},
}

ALL_SCHEMAS = [READ, CHECK, CREATE, VIEW]
