# e-invoice: read, check, view and create EU e-invoices in Hermes Agent

![e-invoice: XRechnung, ZUGFeRD and Factur-X in plain sight. Hermes Agent plugin](docs/banner.png)

![Terminal demo: an XRechnung as raw XML, the check that finds two wrong totals, and the readable page](docs/demo.gif)

*Real output of v1.0.0 with an invented invoice. Typing and waiting times are shortened.*

A German XRechnung is plain XML, and a ZUGFeRD or Factur-X invoice is a PDF with XML hidden inside. Nobody can read either one by eye. e-invoice gives Hermes Agent four tools for them:

- **Read** an XRechnung (UBL or CII), a UBL or CII invoice or credit note, or a ZUGFeRD / Factur-X PDF and get the data plus a plain-language summary.
- **Check** it against the EN 16931 business rules and, for an XRechnung, the German BR-DE rules. Every finding has the rule id, a sentence in plain words, the affected field and a fix hint.
- **View** it as one readable, printable HTML page.
- **Create** an XRechnung 3.0 or a plain EN 16931 invoice or credit note (UBL or CII) from structured data. The plugin calculates all sums, checks the result and only then writes the file. It never invents tax numbers, VAT ids, IBANs or Leitweg-IDs: if something is missing it says what, so Hermes can ask you.

Example, a checked invoice where the total without VAT was changed by hand:

```text
Total without VAT (BT-109) is 1.00, but lines minus allowances plus charges is 783.22.   [BR-CO-13, error]
Total with VAT (BT-112) is 932.03, but total without VAT plus VAT is 149.81.             [BR-CO-15, error]
```

![The reading view of an XRechnung, made with einvoice_view](docs/view.png)

Rule based: no model calls, no network, standard library only. It reads a file only when you or the model name a path.

**This is not the official validator and not tax advice.** The reference for a binding answer is the validator of the KoSIT (the German standards office for IT in public administration). e-invoice was measured against that validator, and the numbers are in [Tested](#tested), including what it does not catch.

## Who it is for

- **Small businesses and freelancers in Germany and the EU** who now receive XRechnung or ZUGFeRD files and want to know what is in them, or who must send one. In Germany an invoice from one business to another has to be an e-invoice when both are established there (section 14 (2) UStG). For supplies made in 2027, paper is still allowed until 31 December 2027 if the issuer's total turnover in the previous calendar year was at most 800,000 euros, and so is a simple PDF if the recipient agrees (section 27 (38) UStG). There are exceptions, for example invoices of up to 250 euros and invoices of small businesses under section 19 UStG (sections 33 and 34a UStDV). Wording checked on 28 December 2026. The plugin makes no other legal statements. Ask your tax advisor.
- **Bookkeepers and agencies** who want a quick plain-language first look before a file goes to the accounting system. As a starting point: it does not replace the official validator, does not send anything over Peppol and does not archive.
- **Developers** who want a dependency-free reader and writer for EN 16931 data in Python.

## Beyond this plugin

e-invoice is free and stays free. A real invoice process needs your own systems, so it is not a public plugin:

- reading incoming e-invoices from a mailbox and booking them in your accounting software;
- creating invoices from your own orders, time tracking or shop, with your numbering and approval step;
- sending over Peppol or the portals of public buyers, and legally required archiving.

[MadeByBrain](https://madebybrain.com), the maintainer of this plugin, plans and builds such Hermes setups for businesses.

## Install

```bash
hermes plugins install MadeByBrain/hermes-extensions/plugins/e-invoice --enable
```

To install one exact version, pin the commit (`--ref` takes a full 40 character commit SHA, not a tag):

```bash
hermes plugins install MadeByBrain/hermes-extensions/plugins/e-invoice --ref <commit-sha> --enable
```

Requires Hermes Agent v1.1.1 or newer (tested on v1.1.1 and v1.1.2; the plugin only uses the classic `register(ctx)` interface). No Python dependencies. A running gateway loads the plugin after `hermes gateway restart`.

## What Hermes can do with it

| Tool | What it does |
|---|---|
| `einvoice_read` | Reads `.xml` (UBL 2.1 Invoice and CreditNote, UN/CEFACT CII D16B) or `.pdf` with embedded XML. Returns normalized data and a short summary. A PDF without embedded XML is reported as "not an e-invoice". |
| `einvoice_check` | EN 16931 rules (mandatory fields BR-01 to BR-65, calculation rules BR-CO-*, decimals BR-DEC-*, VAT category rules for S, Z, E, AE, K, G, O, L, M) and, for an XRechnung, BR-DE-*. Plus plausibility notes (IBAN checksum, VAT id format, due date, missing delivery date). |
| `einvoice_create` | Builds `xrechnung-ubl`, `xrechnung-cii`, `en16931-ubl` or `en16931-cii` from structured data: invoice, credit note, corrected invoice, partial and prepayment invoice. Payment by transfer, SEPA direct debit, card or cash; of a card only the last four digits are written. Reads the written XML back and checks it. When the check fails, no file is written. Never overwrites a file. |
| `einvoice_view` | One self-contained HTML page in English or German (no scripts, no external resources, prints on A4). Codes are written out: units, payment means, VAT categories and structured cash discount lines. If somebody else than the seller gets the money, that name stands first in the payment box. |

Also: `hermes e-invoice read|check|view|create <file> [--json]`, the slash command `/e-invoice <path>` (read plus check) and the skill `e-invoice:handle-invoice`, which tells Hermes when to use the tools. Hermes lists plugin tools through Tool Search; the skill makes the model look for them.

Findings carry one of three severities: `error` (the invoice would be rejected), `warning` (worth a look) and `info`. The answer says `valid: true` only when there is no error.

## Settings

Set with `hermes config set plugins.entries.e-invoice.settings.<key> <value>`, or in the plugin form of the Desktop app.

| Key | Default | Meaning |
|---|---|---|
| `language` | `auto` | Language of messages and summaries: `auto` (German for German invoices and XRechnung, otherwise English), `en`, `de` |
| `max_file_mb` | `20` | Largest file and largest embedded XML that is read (1 to 200) |
| `output_dir` | empty | Where created XML and HTML files go. Empty means `<HERMES_HOME>/plugin-data/e-invoice/out/` |
| `seller` | `{}` | Your seller data as default for `einvoice_create` (name, street, postcode, city, country, vat_id, tax_number, contact_name, phone, email, endpoint_id) |

## What it does not do

- It is **not the official validator.** No XML schema validation, no Peppol rules (only the one that asks for the business process id in an XRechnung), no syntax rules of UBL or CII, and only parts of the code lists (currency, country, invoice type, payment means, VAT category; units only as a warning). The next section lists what the comparison with the official validator did not catch.
- **No ZUGFeRD PDF output.** A ZUGFeRD PDF needs PDF/A-3, which this plugin does not produce. It writes XML only.
- **No sending** (Peppol, portals), **no archiving**, no signature checks.
- **ZUGFeRD 1.0** (`CrossIndustryDocument`) is recognized and reported as outdated, not checked. Profiles MINIMUM and BASIC WL have no invoice lines; they are read and only their totals can be checked.
- **No tax or legal advice.** Which VAT category applies is your decision; the plugin only checks that the data hangs together.
- Created invoices use the German standard exemption phrases for categories AE, K, G and O if you give none (reported as `defaults_used`). Category E needs your own text, or `small_business: true` for section 19 UStG.

## Data and privacy

No network calls, no model calls from inside the plugin. Files are read only from paths that you or the model name, and only `.xml` and `.pdf`. XML with a DOCTYPE or ENTITY declaration is refused before parsing, embedded XML in PDFs is unpacked with a size cap, and files above `max_file_mb` are refused. Created files and HTML views are written to the output folder and never overwrite an existing file. The tool results (invoice data) go to your model provider like any other tool result. The plugin stores nothing else.

## Tested

All comparisons from 27 December 2026 on Hermes Agent v1.1.1, against KoSIT validator 1.6.3 with the XRechnung configuration 3.0.2 (release 2026-08-31), the official XRechnung test suite (release 2026-08-31) and the ZUGFeRD corpus (commit 031269e9, 16 December 2026). The comparison scripts are not part of the plugin.

| Comparison | Result |
|---|---|
| Official XRechnung test suite, 86 invoices (UBL and CII) | 86 accepted by KoSIT and by e-invoice. 0 invoices that e-invoice rejects and KoSIT accepts. |
| 56 invoices made with `einvoice_create` (14 scenarios in 4 formats: 19 %, mixed 7 and 19 %, reverse charge, intra-community supply, small business, discounts and charges, cash discount text, credit note, hourly billing with period, customer abroad, not subject to VAT, prepayment, corrected invoice, four-decimal prices) | 56 of 56 accepted by KoSIT. |
| 1,000 random invoices made with `einvoice_create` (odd quantities, prices with up to four decimals, discounts, surcharges, seven VAT situations, four currencies, transfer, direct debit, card, cash; all four formats) | 1,000 of 1,000 accepted by KoSIT. An earlier run of 349 found two files with a VAT amount of "-0.00", which KoSIT refuses; fixed before this run. |
| 143 invoices damaged on purpose, one error each (72 kinds, UBL and CII) | 134 rejected by both. 2 rejected only by KoSIT (a missing element that the XML schema requires, and a Peppol rule about empty elements). 0 rejected only by e-invoice. 7 accepted by both: KoSIT reports the cases as warnings, e-invoice too. In 123 of the 134 shared rejections both name at least one identical rule id; in 89 the rule sets are identical. |
| ZUGFeRD corpus, 151 PDFs | 125 read (82.8 %). 22 are ZUGFeRD 1.0 and reported as outdated, 2 are a pre-release XML format that is not recognized, 1 has XML that is not well-formed (refused), 1 is a plain PDF without XML (reported). |
| XML from those PDFs and the corpus XML files, where KoSIT finds a matching scenario (123 files) | 99 accepted by both, 3 rejected by both, 0 rejected only by e-invoice, 21 rejected only by KoSIT (see below). |
| Offline tests | 92 tests, no skips (`python -m unittest discover -s tests`). `hermes plugins validate --json`: all checks ok, `warnings: []`. |

What KoSIT catches and e-invoice does not, seen in this comparison: XML schema errors, the Peppol rules (for example empty elements), UBL and CII syntax rules (for example CII-SR-465, CII-DT-031), and code lists that e-invoice does not carry (electronic address schemes BR-CL-25, some others). The corpus contains files that are meant to fail for exactly these reasons. Use the official validator for a binding answer.

Three rules are reported by this KoSIT configuration as warnings and are therefore warnings here too: BR-DE-17 (invoice type outside the XRechnung list), BR-DE-19 (IBAN checksum) and BR-DE-26 (corrected invoice without a reference). BR-CO-25 (due date or payment terms for a positive amount) was not enforced by this validator version and is a warning here. BR-DE-20 (IBAN of the debited account) is a warning in both as well. The direct debit rules BR-DE-30 and BR-DE-31 were compared with 12 damaged files: same result in all 12.

- **Live run** (Hermes Agent v1.1.1, isolated `HERMES_HOME`, installed through a local Git repository, Gemini 3.7 Flash over OpenRouter): three turns in German. The model found the tools through Tool Search (`tool_describe`, then `tool_call`) and called `einvoice_read` for an incoming invoice, `einvoice_check` for an invoice with a wrong total (it reported BR-CO-13 and BR-CO-15 and the fix), and `einvoice_create` for a new XRechnung from a text with all data. The created file was then accepted by the KoSIT validator. `hermes e-invoice check <file>` ran in the same home.
- **Second live run** (28 December 2026, Hermes Agent v1.1.2, a new `HERMES_HOME`, Claude Haiku 5.5 over OpenRouter, in German). Asked whether a ZUGFeRD PDF is in order, the model called `einvoice_check` and `einvoice_read` and explained the one warning. Asked for an XRechnung without an IBAN, it did not invent one, it asked for it. With the IBAN it created the file, and the KoSIT validator accepted it. Asked only what a ZUGFeRD PDF says, it read the visible page with Hermes' own `read_file` instead of the embedded XML: ask for a check if you want the data that counts. `/e-invoice <pdf>` in the terminal and `hermes e-invoice read`, `check` and `view` ran in the same home.
- **Not tested live:** Desktop app, TUI, messaging gateways, the API server. The tools are plain functions, so the code path is the same, but that is an assumption.

## License

MIT, see [LICENSE](LICENSE). Maintained by [MadeByBrain](https://madebybrain.com).
