"""One-file HTML view of an invoice: no scripts, no external resources, printable on A4."""
from __future__ import annotations

import re
from decimal import Decimal
from html import escape
from typing import Dict, List, Optional, Tuple

from .model import Address, AllowanceCharge, Invoice, Party, decimals_of, fmt_amount, fmt_plain
from .rules import Finding

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

T: Dict[str, Tuple[str, str]] = {   # key: (English, German)
    "from": ("From", "Von"), "to": ("Bill to", "Rechnung an"), "date": ("Invoice date", "Rechnungsdatum"), "due": ("Due", "Fällig"),
    "delivery": ("Delivery", "Lieferung"), "period": ("Service period", "Leistungszeitraum"), "ref": ("Buyer reference", "Käuferreferenz"),
    "order": ("Order", "Bestellung"), "contract": ("Contract", "Vertrag"), "project": ("Project", "Projekt"), "previous": ("Refers to invoice", "Bezug auf Rechnung"),
    "vatid": ("VAT ID", "USt-IdNr."), "taxno": ("Tax number", "Steuernummer"), "register": ("Register no.", "Registernr."), "contact": ("Contact", "Kontakt"),
    "item": ("Description", "Beschreibung"), "qty": ("Quantity", "Menge"), "price": ("Unit price", "Einzelpreis"), "vat": ("VAT", "USt"), "net": ("Net", "Netto"),
    "sum": ("Sum of lines", "Summe der Positionen"), "allow": ("Discount", "Nachlass"), "charge": ("Surcharge", "Zuschlag"), "totnet": ("Total without VAT", "Summe netto"),
    "on": ("on", "auf"), "gross": ("Total with VAT", "Summe brutto"), "prepaid": ("Already paid", "Bereits gezahlt"), "round": ("Rounding", "Rundung"),
    "payable": ("Amount due", "Zu zahlen"), "payable_credit": ("Amount credited", "Gutschriftbetrag"), "pay": ("Payment", "Zahlung"), "holder": ("Account holder", "Kontoinhaber"),
    "remit": ("Payment reference", "Verwendungszweck"), "mandate": ("Mandate reference", "Mandatsreferenz"), "creditor": ("Creditor identifier", "Gläubiger-ID"),
    "debited": ("Debited account", "Belastetes Konto"), "card": ("Card ending in", "Karte mit Endziffern"), "terms": ("Terms", "Bedingungen"), "notes": ("Notes", "Hinweise"),
    "files": ("Attachments in the file", "Anlagen in der Datei"), "check": ("Check", "Prüfung"), "ok": ("No errors found", "Keine Fehler gefunden"),
    "bad1": ("1 error", "1 Fehler"), "bad": ("%d errors", "%d Fehler"), "reading": ("Reading view", "Leseansicht"),
    "legal": ("The invoice is the XML data, not this page.", "Maßgeblich ist die XML-Datei, nicht diese Seite."),
    "foot": ("Made by the e-invoice plugin for Hermes Agent. The check does not replace the official validator.",
             "Erstellt vom Plugin e-invoice für Hermes Agent. Die Prüfung ersetzt nicht den amtlichen Prüfer."),
    "payee": ("Paid to", "Zahlungsempfänger"), "taxrep": ("Tax representative", "Steuervertreter"),
    "nolines": ("This profile carries no invoice lines.", "Dieses Profil enthält keine Rechnungspositionen."),
    "error": ("Error", "Fehler"), "warning": ("Warning", "Warnung"), "info": ("Note", "Hinweis"),
    "skonto": ("%s %% cash discount when paid within %s days", "%s %% Skonto bei Zahlung innerhalb von %s Tagen"),
    "late": ("%s %% interest from %s days after the due date", "%s %% Verzugszinsen ab %s Tagen nach Fälligkeit"),
}
KINDS = {"380": ("Invoice", "Rechnung"), "381": ("Credit note", "Gutschrift"), "384": ("Corrected invoice", "Korrekturrechnung"),
         "389": ("Self-billed invoice", "Gutschrift (Selbstabrechnung)"), "326": ("Partial invoice", "Teilrechnung"), "386": ("Prepayment invoice", "Vorauszahlungsrechnung"),
         "875": ("Partial construction invoice", "Teilrechnung (Bau)"), "876": ("Partial final construction invoice", "Teilschlussrechnung (Bau)"),
         "877": ("Final construction invoice", "Schlussrechnung (Bau)")}
UNITS = {"C62": ("pcs", "Stk."), "H87": ("pcs", "Stk."), "XPP": ("pcs", "Stk."), "HUR": ("h", "Std."), "DAY": ("days", "Tage"), "WEE": ("weeks", "Wochen"), "MON": ("months", "Monate"),
         "ANN": ("years", "Jahre"), "MIN": ("min", "Min."), "KGM": ("kg", "kg"), "GRM": ("g", "g"), "TNE": ("t", "t"), "LTR": ("l", "l"), "MTR": ("m", "m"), "CMT": ("cm", "cm"),
         "MMT": ("mm", "mm"), "KMT": ("km", "km"), "MTK": ("m\u00b2", "m\u00b2"), "MTQ": ("m\u00b3", "m\u00b3"), "KWH": ("kWh", "kWh"), "LS": ("flat rate", "pauschal"),
         "SET": ("set", "Set"), "XPK": ("packs", "Pakete"), "XBX": ("boxes", "Kartons")}
MEANS = {"10": ("Cash", "Bar"), "20": ("Cheque", "Scheck"), "30": ("Bank transfer", "Überweisung"), "31": ("Bank transfer", "Überweisung"), "42": ("Bank transfer", "Überweisung"),
         "48": ("Card", "Karte"), "49": ("Direct debit", "Lastschrift"), "54": ("Credit card", "Kreditkarte"), "55": ("Debit card", "Debitkarte"),
         "57": ("Standing agreement", "Dauerauftrag"), "58": ("SEPA bank transfer", "SEPA-Überweisung"), "59": ("SEPA direct debit", "SEPA-Lastschrift"), "97": ("Offset", "Verrechnung")}
CATS = {"Z": ("zero rated", "Nullsatz"), "E": ("exempt", "steuerfrei"), "AE": ("reverse charge", "Reverse Charge"), "K": ("intra-EU supply", "innergem. Lieferung"),
        "G": ("export", "Ausfuhr"), "O": ("no VAT", "nicht steuerbar"), "L": ("IGIC", "IGIC"), "M": ("IPSI", "IPSI")}

CSS = """*{box-sizing:border-box}body{margin:0;background:#e9edf3;color:#16213a;font:14px/1.5 Inter,"Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;font-variant-numeric:tabular-nums}
.top{max-width:840px;margin:26px auto 12px;padding:0 4px;display:flex;align-items:center;gap:12px;color:#55617a;font-size:13px}.top b{color:#16213a}.top span:last-child{margin-left:auto}
.pill{padding:4px 12px;border-radius:99px;font-weight:650;font-size:12.5px;white-space:nowrap}.ok{background:#d9f2e3;color:#0d5a31}.bad{background:#fbdcdf;color:#8c1022}
.sheet{max-width:840px;margin:0 auto 26px;background:#fff;border-radius:6px;box-shadow:0 1px 2px rgba(16,32,64,.10),0 18px 50px rgba(16,32,64,.13);overflow:hidden}
.band{height:6px;background:linear-gradient(90deg,#0f2f57,#0e7c86)}.in{padding:44px 54px 40px}
header{display:flex;justify-content:space-between;gap:40px;align-items:flex-start}.who{font-size:21px;font-weight:750;letter-spacing:-.01em;line-height:1.25;color:#0f2f57}.sub{color:#55617a;font-size:13px;margin-top:5px}
.kind{text-align:right;flex:0 0 auto;max-width:55%}.kind div{font-size:12.5px;color:#55617a}.kind strong{display:block;font-size:25px;letter-spacing:-.02em;line-height:1.2;color:#16213a;overflow-wrap:anywhere}
h2{font-size:11.5px;font-weight:650;color:#0e6f79;margin:0 0 7px;letter-spacing:.02em}.two{display:grid;grid-template-columns:1fr 1fr;gap:40px;margin-top:34px}.two strong{font-size:15px}.dim{color:#55617a}
.facts{display:grid;grid-template-columns:repeat(4,1fr);margin:30px 0 32px;border:1px solid #dfe5ee;border-radius:8px;overflow:hidden;background:#dfe5ee;gap:1px}.facts div{background:#f8fafc;padding:11px 13px;overflow-wrap:anywhere}.facts small{display:block;color:#55617a;font-size:11.5px}.facts b{font-weight:650;font-size:13px}.facts i{font-style:normal;white-space:nowrap}
table{width:100%;border-collapse:collapse}thead{display:table-header-group}th{font-size:11.5px;font-weight:650;color:#55617a;text-align:left;padding:0 0 8px;border-bottom:1.5px solid #16213a}td{padding:12px 0;border-bottom:1px solid #e5eaf1;vertical-align:top;overflow-wrap:anywhere}tr{break-inside:avoid}
.n{text-align:right;white-space:nowrap;padding-left:18px}td b{font-weight:650}td small{display:block;color:#55617a;font-size:12.5px;line-height:1.45}.no{color:#8590a6;width:34px}
.end{display:grid;grid-template-columns:1fr 1fr;gap:40px;margin-top:26px;break-inside:avoid}.pay{background:#f8fafc;border:1px solid #dfe5ee;border-radius:8px;padding:16px 18px}.pay p{margin:0 0 9px;overflow-wrap:anywhere}.pay p:last-child{margin:0}.pay small{display:block;color:#55617a;font-size:11.5px}.iban{font-size:14.5px;font-weight:650;letter-spacing:.01em}
.sum div{display:flex;justify-content:space-between;gap:20px;padding:4.5px 0}.sum span:last-child{white-space:nowrap}.sum .line{border-top:1px solid #cfd7e3;margin-top:5px;padding-top:9px;font-weight:650}
.sum .due{margin-top:12px;background:#0f2f57;color:#fff;border-radius:8px;padding:14px 18px;align-items:baseline}.due span:first-child{font-size:13.5px}.due span:last-child{font-size:23px;font-weight:750;letter-spacing:-.01em}
.more{margin-top:30px}.more p{margin:0 0 6px;overflow-wrap:anywhere}.f{display:grid;grid-template-columns:74px 1fr;gap:12px;padding:8px 0;border-bottom:1px solid #e5eaf1}.f i{font-style:normal;font-weight:650;font-size:12.5px}.f .error{color:#a5122a}.f .warning{color:#8a5a00}.f .info{color:#55617a}.f small{color:#8590a6}
footer{margin-top:34px;padding-top:14px;border-top:1px solid #e5eaf1;color:#6a768d;font-size:12px}
@media(max-width:700px){.in{padding:28px 20px}header,.two,.end{display:block}.kind{text-align:left;margin-top:18px}.two>div+div,.sum{margin-top:24px}.facts{grid-template-columns:1fr 1fr}.top{flex-wrap:wrap}}
@media print{@page{size:A4;margin:13mm 12mm}body{background:#fff;font-size:12px;-webkit-print-color-adjust:exact;print-color-adjust:exact}.top{margin:0 0 8px;font-size:10.5px}.sheet{box-shadow:none;border-radius:0;max-width:none;margin:0}.in{padding:22px 0 0}}"""


class _Text:
    """Words, numbers and dates in the language of the view."""

    def __init__(self, lang: str):
        self.de = lang == "de"

    def __call__(self, key: str) -> str:
        return T[key][self.de]

    def of(self, table: Dict[str, Tuple[str, str]], key: str) -> str:
        return table[key][self.de] if key in table else ""

    def number(self, value: Optional[Decimal], places: int = 2) -> str:
        if value is None:
            return ""
        digits = fmt_amount(abs(value), places)
        whole, _, frac = digits.partition(".")
        whole = re.sub(r"(?<=\d)(?=(?:\d{3})+$)", "." if self.de else ",", whole)
        sign = "\u2212" if value < 0 and digits.strip("0.") else ""
        return sign + whole + (("," if self.de else ".") + frac if frac else "")

    def plain(self, value: Optional[Decimal]) -> str:
        """Without trailing zeros: quantities and rates."""
        return "" if value is None else self.number(value, len(fmt_plain(value).partition(".")[2]))

    def day(self, iso: str) -> str:
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", iso or "")
        if not m or not 1 <= int(m[2]) <= 12:
            return iso
        return "%s.%s.%s" % (m[3], m[2], m[1]) if self.de else "%d %s %s" % (int(m[3]), MONTHS[int(m[2]) - 1], m[1])

    def span(self, start: str, end: str) -> str:
        return "%s %s %s" % (self.day(start) or "...", "bis" if self.de else "to", self.day(end) or "...")


def _note(text: str) -> str:
    """Without the subject code that some systems put in front ("#AAC#Text")."""
    return re.sub(r"^#[A-Z]{3}#", "", text.strip())


def _addr(a: Address) -> List[str]:
    return [x for x in (a.street, a.street2, a.street3, ("%s %s" % (a.postcode, a.city)).strip(), a.subdivision, a.country) if x]


def _lines(rows: List[str]) -> str:
    return "<br>".join(escape(r) for r in rows if r)


def _party(p: Party, t: _Text, address: bool = True) -> str:
    ids = ["%s %s" % (t(k), v) for k, v in (("vatid", p.vat_id), ("taxno", p.tax_id), ("register", p.legal_id)) if v]
    c = p.contact
    contact = [x for x in (c.name, c.phone, c.email) if x]
    out = "<strong>%s</strong><br>%s" % (escape(p.name or "?"), _lines(([p.trading_name] if p.trading_name and p.trading_name != p.name else []) + (_addr(p.address) if address else [])))
    small = _lines(ids + (["%s: %s" % (t("contact"), contact[0])] + contact[1:] if contact else []))
    return out + ("<div class=\"dim\" style=\"margin-top:8px;font-size:13px\">%s</div>" % small if small else "")


def _vat(cat: str, rate: Optional[Decimal], t: _Text) -> str:
    if cat in ("S", "") and rate is not None:
        return "%s\u00a0%%" % t.plain(rate)
    return t.of(CATS, cat) or cat


def _iban(value: str) -> str:
    s = re.sub(r"\s+", "", value)
    return " ".join(s[i:i + 4] for i in range(0, len(s), 4))


def _terms(text: str, t: _Text) -> str:
    """Payment terms, with the structured cash discount lines of an XRechnung in words."""
    out = []
    for row in text.splitlines():
        m = re.fullmatch(r"#(SKONTO|VERZUG)#TAGE=(\d{1,4})#PROZENT=(\d{1,3}\.\d{2})#(?:BASISBETRAG=-?\d{1,18}\.\d{2}#)?", row.strip())
        if m:
            out.append(escape(t("skonto" if m[1] == "SKONTO" else "late") % (t.plain(Decimal(m[3])), m[2])))
        elif row.strip():
            out.append(escape(row.strip()))
    return "<br>".join(out)


def _ac_label(a: AllowanceCharge, t: _Text) -> str:
    text = t("charge" if a.is_charge else "allow")
    if a.reason:
        says_it = a.is_charge or re.search(r"rabatt|nachlass|skonto|bonus|discount|allowance|rebate", a.reason, re.I)
        text = a.reason if says_it else "%s: %s" % (text, a.reason)
    return text + (" (%s %%)" % t.plain(a.percent) if a.percent is not None else "")


def _table(doc: Invoice, t: _Text, cur: str) -> str:
    if not doc.lines:
        return "<p class=\"dim\">%s</p>" % escape(t("nolines"))
    out = ["<table><thead><tr><th></th><th>%s</th><th class=\"n\">%s</th><th class=\"n\">%s</th><th class=\"n\">%s</th><th class=\"n\">%s (%s)</th></tr></thead><tbody>" % (
        t("item"), t("qty"), t("price"), t("vat"), t("net"), cur)]
    for ln in doc.lines:
        more = [ln.description, ln.note]
        if ln.period_start or ln.period_end:
            more.append("%s: %s" % (t("period"), t.span(ln.period_start, ln.period_end)))
        more += ["%s: %s" % (_ac_label(a, t), ("+" if a.is_charge else "") + t.number(a.amount if a.is_charge else -a.amount))
                 for a in ln.allowances + ln.charges if a.amount is not None]
        base = " / %s" % t.plain(ln.price_base_qty) if ln.price_base_qty is not None and ln.price_base_qty != 1 else ""
        out.append("<tr><td class=\"no\">%s</td><td><b>%s</b>%s</td><td class=\"n\">%s %s</td><td class=\"n\">%s%s</td><td class=\"n\">%s</td><td class=\"n\"><b>%s</b></td></tr>" % (
            escape(ln.id), escape(ln.name), "".join("<small>%s</small>" % escape(x).replace("\n", "<br>") for x in more if x),
            escape(t.plain(ln.quantity)), escape(t.of(UNITS, ln.unit) or ln.unit), t.number(ln.price, max(2, min(6, decimals_of(ln.price)))), escape(base),
            escape(_vat(ln.vat_cat, ln.vat_rate, t)), t.number(ln.net)))
    return "".join(out) + "</tbody></table>"


def _sums(doc: Invoice, t: _Text, cur: str) -> str:
    s = doc.totals
    rows: List[Tuple[str, str, str]] = []

    def add(label: str, value: Optional[Decimal], cls: str = "") -> None:
        if value is not None:
            rows.append((cls, label, t.number(value)))

    if doc.allowances or doc.charges:
        add(t("sum"), s.lines)
        for a in doc.allowances:
            add(_ac_label(a, t), -a.amount if a.amount is not None else None)
        for a in doc.charges:
            add(_ac_label(a, t), a.amount)
    add(t("totnet"), s.net, "line" if rows else "")
    for v in doc.vat:
        label = "%s %s" % (t("vat"), _vat(v.category, v.rate, t))
        add("%s %s %s" % (label, t("on"), t.number(v.taxable)) if v.taxable is not None else label, v.tax)
    if not doc.vat:
        add(t("vat"), s.vat)
    add(t("gross"), s.gross, "line")
    if s.prepaid:
        add(t("prepaid"), -s.prepaid)
    if s.rounding:
        add(t("round"), s.rounding)
    out = ["<div class=\"%s\"><span>%s</span><span>%s</span></div>" % (cls, escape(label), value) for cls, label, value in rows]
    if s.payable is not None:
        key = "payable_credit" if doc.kind == "CreditNote" or doc.type_code == "381" else "payable"
        out.append("<div class=\"due\"><span>%s</span><span>%s %s</span></div>" % (t(key), t.number(s.payable), cur))
    return "".join(out)


def _payment(doc: Invoice, t: _Text) -> str:
    out: List[str] = []

    def row(label: str, value: str, cls: str = "") -> None:
        if value:
            out.append("<p><small>%s</small><span class=\"%s\">%s</span></p>" % (escape(label), cls, value))

    if doc.payee.present:                     # somebody else than the seller gets the money: say so first
        row(t("payee"), "<b>%s</b>" % escape(doc.payee.name or "?"))
    for p in doc.payments:
        name = t.of(MEANS, p.means_code) or p.means_text or p.means_code
        if name:
            out.append("<p><b>%s</b></p>" % escape(name))
        for a in p.accounts:
            row("IBAN", escape(_iban(a.iban)), "iban")
            row("BIC", escape(a.bic))
            row(t("holder"), escape(a.name))
        row(t("card"), escape(p.card_id))
        row(t("mandate"), escape(p.mandate_id))
        row(t("creditor"), escape(doc.creditor_id if p.mandate_id or p.debited_iban else ""))
        row(t("debited"), escape(_iban(p.debited_iban)))
        row(t("remit"), escape(p.remittance))
    row(t("terms"), _terms(doc.payment_terms, t))
    return "<div class=\"pay\"><h2>%s</h2>%s</div>" % (t("pay"), "".join(out)) if out else "<div></div>"


def _facts(doc: Invoice, t: _Text) -> str:
    period = t.span(doc.period_start, doc.period_end) if doc.period_start or doc.period_end else ""
    prev = ", ".join(num + (" (%s)" % t.day(day) if day else "") for num, day in doc.preceding)
    items = [("date", t.day(doc.issue_date)), ("due", t.day(doc.due_date)), ("delivery", t.day(doc.delivery.date)), ("period", period), ("ref", doc.buyer_reference),
             ("order", doc.order_ref), ("contract", doc.contract_ref), ("project", doc.project_ref), ("previous", prev)]
    cells = ["<div><small>%s</small><b>%s</b></div>" % (t(k), re.sub(r"(\d{1,2}[. ][\w.]{2,3}[. ]\d{4})", r"<i>\1</i>", escape(v))) for k, v in items if v]
    cells += ["<div></div>"] * (-len(cells) % 4)
    return "<div class=\"facts\">%s</div>" % "".join(cells)


def render_html(doc: Invoice, findings: List[Finding], lang: str, fmt_label: str) -> str:
    t = _Text(lang)
    kind = t.of(KINDS, doc.type_code) or KINDS["381" if doc.kind == "CreditNote" else "380"][t.de]
    cur = escape(doc.currency)
    errors = sum(1 for f in findings if f.severity == "error")
    status = t("ok") if not errors else t("bad1") if errors == 1 else t("bad") % errors
    s = doc.seller
    out = ["<!doctype html><html lang=\"%s\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>%s %s</title><style>%s</style></head><body>" % (
        "de" if t.de else "en", escape(kind), escape(doc.number), CSS)]
    out.append("<div class=\"top\"><span><b>%s</b> &middot; %s</span><span>%s</span><span class=\"pill %s\">%s</span></div>" % (
        t("reading"), escape(fmt_label), t("legal"), "bad" if errors else "ok", status))
    out.append("<main class=\"sheet\"><div class=\"band\"></div><div class=\"in\"><header><div><div class=\"who\">%s</div><div class=\"sub\">%s</div></div><div class=\"kind\"><div>%s</div><strong>%s</strong></div></header>" % (
        escape(s.name or "?"), escape(", ".join(_addr(s.address))), escape(kind), escape(doc.number or "?")))
    out.append("<div class=\"two\"><div><h2>%s</h2>%s</div><div><h2>%s</h2>%s</div></div>" % (t("to"), _party(doc.buyer, t), t("from"), _party(s, t, address=False)))
    out.append(_facts(doc, t))
    d = doc.delivery
    if d.name or d.address.present():
        out.append("<p class=\"dim\">%s: %s</p>" % (t("delivery"), escape(", ".join(([d.name] if d.name else []) + _addr(d.address)))))
    out.append(_table(doc, t, cur))
    out.append("<div class=\"end\">%s<div class=\"sum\">%s</div></div>" % (_payment(doc, t), _sums(doc, t, cur)))
    rep = doc.tax_rep
    notes = [v.reason for v in doc.vat if v.reason] + [_note(n) for n in doc.notes]
    if rep.present:
        notes.append("%s: %s" % (t("taxrep"), ", ".join([rep.name] + _addr(rep.address) + ([rep.vat_id] if rep.vat_id else []))))
    if notes:
        out.append("<div class=\"more\"><h2>%s</h2>%s</div>" % (t("notes"), "".join("<p>%s</p>" % escape(n).replace("\n", "<br>") for n in notes)))
    files = [a.filename or a.ref_id or a.description for a in doc.attachments]
    if any(files):
        out.append("<div class=\"more\"><h2>%s</h2><p>%s</p></div>" % (t("files"), escape(", ".join(f for f in files if f))))
    if findings:
        out.append("<div class=\"more\"><h2>%s</h2>" % t("check"))
        for f in findings[:60]:
            sev = f.severity if f.severity in ("error", "warning") else "info"
            out.append("<div class=\"f\"><i class=\"%s\">%s</i><span>%s <small>%s</small></span></div>" % (sev, t(sev), escape(f.de if t.de else f.en), escape(f.rule)))
        out.append("</div>")
    out.append("<footer>%s</footer></div></main></body></html>" % escape(t("foot")))
    return "".join(out)
