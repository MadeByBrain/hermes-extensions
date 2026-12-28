"""Rule engine: EN 16931 business rules, XRechnung (BR-DE) and plausibility checks.

Rule IDs follow the public naming. All logic and all texts are our own; nothing is taken from the
CEN or KoSIT Schematron files.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable, List, Optional

from . import codes
from .messages import REQUIRED, bt_name, render
from .model import Invoice, decimals_of, q2

ZERO = Decimal(0)
TOL = Decimal("0.02")


@dataclass
class Finding:
    rule: str
    severity: str          # error, warning, info
    group: str             # en16931, xrechnung, plausibility, format
    field: str = ""
    line: str = ""
    en: str = ""
    de: str = ""

    def as_dict(self, lang: str = "en") -> dict:
        d = {"rule": self.rule, "severity": self.severity, "group": self.group,
             "message": self.de if lang == "de" else self.en}
        if self.field:
            d["field"] = self.field
            d["field_name"] = bt_name(self.field, lang)
        if self.line:
            d["line"] = self.line
        fix = _fix_hint(self, lang)
        if fix:
            d["fix"] = fix
        return d


def _fix_hint(f: Finding, lang: str) -> str:
    if f.rule.startswith("BR-CO-1") and f.rule in ("BR-CO-10", "BR-CO-11", "BR-CO-12", "BR-CO-13", "BR-CO-14", "BR-CO-15", "BR-CO-16", "BR-CO-17"):
        return "Recalculate the totals from the lines (round half up to two decimals) and write the result."
    if f.rule.startswith("PL-") or f.rule.startswith("FMT-"):
        return ""
    if f.field:
        n = bt_name(f.field, lang)
        return ("Set or correct %s (%s)." % (n, f.field)) if lang != "de" else ("%s (%s) ergänzen oder korrigieren." % (n, f.field))
    return ""


def _group(rule: str) -> str:
    if rule.startswith("BR-DE"):
        return "xrechnung"
    if rule.startswith("PL-"):
        return "plausibility"
    if rule.startswith("FMT-"):
        return "format"
    return "en16931"


def _has(s: str) -> bool:
    return bool(s and s.strip())


def _d(x: Optional[Decimal]) -> Decimal:
    return x if x is not None else ZERO


def check(doc: Invoice) -> List[Finding]:
    out: List[Finding] = []

    def add(rule: str, bt: str = "", sev: str = "error", line: str = "", detail=None, **kw) -> None:
        bt = bt or REQUIRED.get(rule, "")
        kw_en = dict(kw)
        kw_de = dict(kw)
        if detail:
            kw_en["detail"], kw_de["detail"] = detail
        if line:
            kw_en["line"] = kw_de["line"] = line
        out.append(Finding(rule, sev, _group(rule), bt, line, render(rule, "en", bt, **kw_en), render(rule, "de", bt, **kw_de)))

    for code, text in doc.issues:
        add("FMT-NUMBER" if code == "bad_number" else "FMT-DATE", value=text)
    xr = doc.is_xrechnung()
    T = doc.totals

    # ------------------------------------------------------------------ mandatory header fields
    if not _has(doc.customization):
        add("BR-01")
    if not _has(doc.number):
        add("BR-02")
    if not _has(doc.issue_date):
        add("BR-03")
    if not _has(doc.type_code):
        add("BR-04")
    elif doc.type_code not in codes.INVOICE_TYPES:
        add("BR-CL-01", "BT-3", value=doc.type_code)
    if not _has(doc.currency):
        add("BR-05")
    elif doc.currency not in codes.CURRENCIES:
        add("BR-CL-04", "BT-5", value=doc.currency)
    if _has(doc.tax_currency) and doc.tax_currency not in codes.CURRENCIES:
        add("BR-CL-05", "BT-6", value=doc.tax_currency)

    for who, party, r_name, r_addr, r_country, ctry_bt in (
            ("seller", doc.seller, "BR-06", "BR-08", "BR-09", "BT-40"), ("buyer", doc.buyer, "BR-07", "BR-10", "BR-11", "BT-55")):
        if not _has(party.name):
            add(r_name)
        if not party.address.present():
            add(r_addr)
        else:
            if not _has(party.address.country):
                add(r_country)
            elif party.address.country not in codes.COUNTRIES:
                add("BR-CL-14", ctry_bt, value=party.address.country)
        if party.endpoint and not _has(party.endpoint_scheme):
            add("BR-62" if who == "seller" else "BR-63")
    if doc.payee.present and not _has(doc.payee.name):
        add("BR-17")
    if doc.tax_rep.present:
        if not _has(doc.tax_rep.name):
            add("BR-18")
        if not doc.tax_rep.address.present():
            add("BR-19")
        elif not _has(doc.tax_rep.address.country):
            add("BR-20")
        if not _has(doc.tax_rep.vat_id):
            add("BR-56")
    if T.lines is None:
        add("BR-12")
    if T.net is None:
        add("BR-13")
    if T.gross is None:
        add("BR-14")
    if T.payable is None:
        add("BR-15")
    if not doc.lines:
        if doc.cii_profile:
            add("PL-PROFILE", sev="info", value=doc.cii_profile)
        else:
            add("BR-16")
    if doc.period_start and doc.period_end and doc.period_end < doc.period_start:
        add("BR-29", "BT-74")
    if doc.tax_point_date and doc.tax_point_code:
        add("BR-CO-03", "BT-7")
    if doc.delivery.present and doc.delivery.address.present() and not _has(doc.delivery.address.country):
        add("BR-57")
    for pid, ref_date in doc.preceding:
        if not _has(pid):
            add("BR-55")
    for att in doc.attachments:
        if not _has(att.ref_id):
            add("BR-52")
    if T.vat_acc is None and _has(doc.tax_currency) and doc.tax_currency != doc.currency:
        add("BR-53")

    # ------------------------------------------------------------------ payment
    for p in doc.payments:
        if not _has(p.means_code):
            add("BR-49")
        elif not re.fullmatch(r"\d{1,3}|ZZZ", p.means_code):
            add("BR-CL-16", "BT-81", value=p.means_code)
        if p.means_code in ("30", "58"):
            if not any(_has(a.iban) for a in p.accounts):
                add("BR-61")
        for a in p.accounts:
            if not _has(a.iban):
                add("BR-50")
        if (p.card_holder and not _has(p.card_id)):
            add("BR-51")

    # ------------------------------------------------------------------ allowances and charges
    def ac_checks(items, is_charge: bool, line: str = "") -> None:
        for ac in items:
            if line:
                rules = ("BR-43", "BR-44", "BR-CO-24") if is_charge else ("BR-41", "BR-42", "BR-CO-23")
            else:
                rules = ("BR-36", "BR-38", "BR-CO-22") if is_charge else ("BR-31", "BR-33", "BR-CO-21")
            if ac.amount is None:
                add(rules[0], line=line)
            if not line and not _has(ac.vat_cat):
                add("BR-37" if is_charge else "BR-32")
            if not _has(ac.reason) and not _has(ac.reason_code):
                add(rules[1], line=line)
                add(rules[2], line=line)

    ac_checks(doc.allowances, False)
    ac_checks(doc.charges, True)

    # ------------------------------------------------------------------ lines
    for idx, ln in enumerate(doc.lines, 1):
        lid = ln.id or str(idx)
        if not _has(ln.id):
            add("BR-21", line=str(idx))
        if ln.quantity is None:
            add("BR-22", line=lid)
        if not _has(ln.unit):
            add("BR-23", line=lid)
        elif ln.unit not in codes.UNITS:
            add("BR-CL-23", "BT-130", sev="warning", line=lid, value=ln.unit)
        if ln.net is None:
            add("BR-24", line=lid)
        if not _has(ln.name):
            add("BR-25", line=lid)
        if ln.price is None:
            add("BR-26", line=lid)
        elif ln.price < 0:
            add("BR-27", line=lid)
        if ln.price_gross is not None and ln.price_gross < 0:
            add("BR-28", line=lid)
        if ln.period_start and ln.period_end and ln.period_end < ln.period_start:
            add("BR-30", line=lid)
        if not _has(ln.vat_cat):
            add("BR-CO-04", "BT-151", line=lid)
        elif ln.vat_cat not in codes.VAT_CATEGORIES:
            add("BR-CL-17", "BT-151", line=lid, value=ln.vat_cat)
        for name, val in ln.attributes:
            if not (_has(name) and _has(val)):
                add("BR-54", line=lid)
        if _has(ln.std_id) and not _has(ln.std_scheme):
            add("BR-64", line=lid)
        if _has(ln.class_code) and not _has(ln.class_scheme):
            add("BR-65", line=lid)
        ac_checks(ln.allowances, False, lid)
        ac_checks(ln.charges, True, lid)
        if ln.origin_country and ln.origin_country not in codes.COUNTRIES:
            add("BR-CL-14", "BT-159", value=ln.origin_country)

    # ------------------------------------------------------------------ VAT breakdown
    if not doc.vat:
        add("BR-CO-18")
    for vb in doc.vat:
        if vb.taxable is None:
            add("BR-45")
        if vb.tax is None:
            add("BR-46")
        if not _has(vb.category):
            add("BR-47")
        elif vb.category not in codes.VAT_CATEGORIES:
            add("BR-CL-17", "BT-118", value=vb.category)
        if vb.rate is None and vb.category != "O":
            add("BR-48")
        if vb.category == "S" and (vb.taxable is None or vb.rate is None) and vb.tax is not None:
            add("BR-CO-17", "BT-117", cat=vb.category, rate=vb.rate if vb.rate is not None else "?", have=vb.tax, want="?")
        if vb.taxable is not None and vb.tax is not None and vb.rate is not None:
            want = q2(vb.taxable * vb.rate / 100)
            if abs(vb.tax - want) > TOL:
                add("BR-CO-17", "BT-117", cat=vb.category, rate=vb.rate, have=vb.tax, want=want)

    # ------------------------------------------------------------------ calculation rules
    line_sum = sum((_d(ln.net) for ln in doc.lines), ZERO)
    allow_sum = sum((_d(a.amount) for a in doc.allowances), ZERO)
    charge_sum = sum((_d(a.amount) for a in doc.charges), ZERO)
    if T.lines is not None and doc.lines and T.lines != line_sum:
        add("BR-CO-10", "BT-106", have=T.lines, want=line_sum)
    if T.allowances is not None and T.allowances != allow_sum:
        add("BR-CO-11", "BT-107", have=T.allowances, want=allow_sum)
    if T.charges is not None and T.charges != charge_sum:
        add("BR-CO-12", "BT-108", have=T.charges, want=charge_sum)
    if T.net is not None and T.lines is not None:
        want = T.lines - _d(T.allowances) + _d(T.charges)
        if T.net != want:
            add("BR-CO-13", "BT-109", have=T.net, want=want)
    if T.vat is not None and doc.vat and all(v.tax is not None for v in doc.vat):
        want = sum((_d(v.tax) for v in doc.vat), ZERO)
        if T.vat != want:
            add("BR-CO-14", "BT-110", have=T.vat, want=want)
    ext = "extension" in doc.customization.lower()  # the XRechnung extension may carry extra amounts: totals only as a note
    sev_tot = "warning" if ext else "error"
    if T.gross is not None and T.net is not None:
        want = T.net + _d(T.vat)
        if T.gross != want:
            add("BR-CO-15", "BT-112", sev=sev_tot, have=T.gross, want=want)
    if T.payable is not None and T.gross is not None:
        want = T.gross - _d(T.prepaid) + _d(T.rounding)
        if T.payable != want:
            add("BR-CO-16", "BT-115", sev=sev_tot, have=T.payable, want=want)
    if T.payable is not None and T.payable > 0 and not doc.due_date and not _has(doc.payment_terms):
        add("BR-CO-25", "BT-9", sev="warning")
    if not (doc.seller.ids or _has(doc.seller.legal_id) or _has(doc.seller.vat_id)):
        add("BR-CO-26", "BT-29")
    for who, val in (("BT-31", doc.seller.vat_id), ("BT-48", doc.buyer.vat_id), ("BT-63", doc.tax_rep.vat_id)):
        if _has(val) and not re.match(r"^(?:%s)" % "|".join(sorted(codes.COUNTRIES - {"1A"} | {"EL"})), val.strip()):
            add("BR-CO-09", who, value=val)

    # decimals
    dec_map = [
        ("BR-DEC-09", "BT-106", T.lines), ("BR-DEC-10", "BT-107", T.allowances), ("BR-DEC-11", "BT-108", T.charges),
        ("BR-DEC-12", "BT-109", T.net), ("BR-DEC-13", "BT-110", T.vat), ("BR-DEC-14", "BT-112", T.gross),
        ("BR-DEC-15", "BT-111", T.vat_acc), ("BR-DEC-16", "BT-113", T.prepaid), ("BR-DEC-17", "BT-114", T.rounding),
        ("BR-DEC-18", "BT-115", T.payable),
    ]
    for ac in doc.allowances:
        dec_map += [("BR-DEC-01", "BT-92", ac.amount), ("BR-DEC-02", "BT-93", ac.base)]
    for ac in doc.charges:
        dec_map += [("BR-DEC-05", "BT-99", ac.amount), ("BR-DEC-06", "BT-100", ac.base)]
    for vb in doc.vat:
        dec_map += [("BR-DEC-19", "BT-116", vb.taxable), ("BR-DEC-20", "BT-117", vb.tax)]
    for ln in doc.lines:
        dec_map.append(("BR-DEC-23", "BT-131", ln.net))
        for ac in ln.allowances:
            dec_map += [("BR-DEC-24", "BT-136", ac.amount), ("BR-DEC-25", "BT-137", ac.base)]
        for ac in ln.charges:
            dec_map += [("BR-DEC-27", "BT-141", ac.amount), ("BR-DEC-28", "BT-142", ac.base)]
    seen_dec = set()
    for rule, bt, val in dec_map:
        if val is not None and decimals_of(val) > 2 and (rule, str(val)) not in seen_dec:
            seen_dec.add((rule, str(val)))
            add(rule, bt, value=val)

    # ------------------------------------------------------------------ VAT category rules
    _vat_category_rules(doc, add)

    # ------------------------------------------------------------------ XRechnung (BR-DE)
    if xr or doc.customization.startswith("urn:xeinkauf.de") or "xrechnung" in doc.customization.lower():
        if not xr:
            add("BR-DE-21", "BT-24", sev="warning")
        _xrechnung(doc, add)

    _plausibility(doc, add)
    return out


def _vat_category_rules(doc: Invoice, add: Callable) -> None:
    seller_ids = _has(doc.seller.vat_id) or _has(doc.seller.tax_id) or _has(doc.tax_rep.vat_id)
    for cat in codes.VAT_CATEGORIES:
        px = codes.RULE_PREFIX[cat]
        lines = [(i, ln) for i, ln in enumerate(doc.lines, 1) if ln.vat_cat == cat]
        dall = [a for a in doc.allowances if a.vat_cat == cat]
        dchg = [a for a in doc.charges if a.vat_cat == cat]
        brk = [v for v in doc.vat if v.category == cat]
        used = bool(lines or dall or dchg)
        if used and not brk:
            add(px + "-01", "BG-23", detail=("A line, allowance or charge uses VAT category %s but the VAT breakdown has no entry for it." % cat,
                                              "Eine Position, ein Nachlass oder Zuschlag nutzt die Steuerkategorie %s, aber die Aufschlüsselung hat keinen Eintrag dazu." % cat))
        if used:
            if cat == "O":
                if _has(doc.seller.vat_id) or _has(doc.tax_rep.vat_id) or _has(doc.buyer.vat_id):
                    add(px + "-02", "BT-31", detail=("With VAT category O (not subject to VAT) no VAT identifier of the seller, the tax representative or the buyer may be given.",
                                                      "Bei Steuerkategorie O (nicht steuerbar) darf keine USt-IdNr. von Verkäufer, Steuervertreter oder Käufer angegeben werden."))
            elif not seller_ids:
                add(px + "-02", "BT-31", detail=("VAT category %s needs the seller VAT identifier, tax number or tax representative VAT identifier." % cat,
                                                  "Steuerkategorie %s braucht USt-IdNr., Steuernummer des Verkäufers oder USt-IdNr. des Steuervertreters." % cat))
            if cat == "K":
                if not _has(doc.seller.vat_id) and not _has(doc.tax_rep.vat_id) or not _has(doc.buyer.vat_id):
                    add(px + "-02", "BT-48", detail=("An intra-community supply needs the seller and the buyer VAT identifier.",
                                                      "Eine innergemeinschaftliche Lieferung braucht die USt-IdNr. von Verkäufer und Käufer."))
            if cat == "AE" and not (_has(doc.buyer.vat_id) or _has(doc.buyer.legal_id)):
                add(px + "-02", "BT-48", detail=("Reverse charge needs the buyer VAT identifier or legal registration identifier.",
                                                  "Reverse Charge braucht die USt-IdNr. oder Registerkennung des Käufers."))
        if cat != "O" and not seller_ids:
            if dall:
                add(px + "-03", "BT-31", detail=("An allowance with VAT category %s needs the seller VAT identifier, tax number or tax representative VAT identifier." % cat,
                                                  "Ein Nachlass mit Steuerkategorie %s braucht USt-IdNr., Steuernummer des Verkäufers oder USt-IdNr. des Steuervertreters." % cat))
            if dchg:
                add(px + "-04", "BT-31", detail=("A charge with VAT category %s needs the seller VAT identifier, tax number or tax representative VAT identifier." % cat,
                                                  "Ein Zuschlag mit Steuerkategorie %s braucht USt-IdNr., Steuernummer des Verkäufers oder USt-IdNr. des Steuervertreters." % cat))
        # rates
        def rate_bad(rate: Optional[Decimal]) -> bool:
            if cat == "S":
                return rate is None or rate <= 0
            if cat in ("L", "M"):
                return rate is None or rate < 0
            if cat == "O":
                return rate is not None
            return rate is None or rate != 0
        for i, ln in lines:
            if rate_bad(ln.vat_rate):
                add(px + "-05", "BT-152", line=ln.id or str(i), detail=("The line VAT rate does not fit VAT category %s." % cat, "Der Steuersatz der Position passt nicht zur Steuerkategorie %s." % cat))
        for a in dall:
            if rate_bad(a.vat_rate):
                add(px + "-06", "BT-96", detail=("The allowance VAT rate does not fit VAT category %s." % cat, "Der Steuersatz des Nachlasses passt nicht zur Steuerkategorie %s." % cat))
        for a in dchg:
            if rate_bad(a.vat_rate):
                add(px + "-07", "BT-103", detail=("The charge VAT rate does not fit VAT category %s." % cat, "Der Steuersatz des Zuschlags passt nicht zur Steuerkategorie %s." % cat))
        # breakdown amounts
        for vb in brk:
            rate = vb.rate if vb.rate is not None else ZERO
            match = (lambda r: (r if r is not None else ZERO) == rate) if cat in ("S", "L", "M") else (lambda r: True)
            base = sum((_d(ln.net) for _, ln in lines if match(ln.vat_rate)), ZERO)
            base -= sum((_d(a.amount) for a in dall if match(a.vat_rate)), ZERO)
            base += sum((_d(a.amount) for a in dchg if match(a.vat_rate)), ZERO)
            if vb.taxable is None and cat == "S":
                add(px + "-08", "BT-116", detail=("The taxable amount is missing.", "Die Bemessungsgrundlage fehlt."))
            if vb.tax is not None and (vb.taxable is None or vb.rate is None) and cat == "S":
                add(px + "-09", "BT-117", detail=("The tax amount cannot be checked because taxable amount or rate is missing.", "Der Steuerbetrag lässt sich nicht prüfen, weil Bemessungsgrundlage oder Satz fehlt."))
            if vb.taxable is not None and abs(vb.taxable - base) > TOL:
                add(px + "-08", "BT-116", detail=("Taxable amount %s for category %s %s %% differs from the sum of the matching lines, allowances and charges (%s)." % (vb.taxable, cat, rate, base),
                                                   "Die Bemessungsgrundlage %s für Kategorie %s %s %% weicht von der Summe der passenden Positionen, Nachlässe und Zuschläge ab (%s)." % (vb.taxable, cat, rate, base)))
            if vb.tax is not None:
                if cat in ("S", "L", "M"):
                    if vb.taxable is not None and vb.rate is not None and abs(vb.tax - q2(vb.taxable * vb.rate / 100)) > TOL:
                        add(px + "-09", "BT-117", detail=("The tax amount does not equal taxable amount times rate.", "Der Steuerbetrag entspricht nicht Bemessungsgrundlage mal Steuersatz."))
                elif vb.tax != 0:
                    add(px + "-09", "BT-117", detail=("For VAT category %s the tax amount must be 0." % cat, "Bei Steuerkategorie %s muss der Steuerbetrag 0 sein." % cat))
            has_reason = _has(vb.reason) or _has(vb.reason_code)
            if cat in ("E", "AE", "K", "G", "O") and not has_reason:
                add(px + "-10", "BT-120", detail=("VAT category %s needs an exemption reason or reason code." % cat, "Steuerkategorie %s braucht einen Befreiungsgrund oder Grundcode." % cat))
            if cat in ("S", "Z", "L", "M") and has_reason:
                add(px + "-10", "BT-120", detail=("VAT category %s must not have an exemption reason." % cat, "Steuerkategorie %s darf keinen Befreiungsgrund haben." % cat))
        if cat == "K" and used:
            if not (doc.delivery.date or doc.period_start or doc.period_end):
                add("BR-IC-11", "BT-72", detail=("An intra-community supply needs an actual delivery date or an invoicing period.", "Eine innergemeinschaftliche Lieferung braucht ein Lieferdatum oder einen Abrechnungszeitraum."))
            if not _has(doc.delivery.address.country):
                add("BR-IC-12", "BT-80", detail=("An intra-community supply needs the delivery country code.", "Eine innergemeinschaftliche Lieferung braucht den Ländercode des Lieferorts."))
        if cat == "O" and used:
            if any(v.category != "O" for v in doc.vat) or len(brk) > 1:
                add("BR-O-11", "BG-23", detail=("With VAT category O the breakdown must contain only that one entry.", "Bei Steuerkategorie O darf die Aufschlüsselung nur diesen einen Eintrag enthalten."))
            if any(ln.vat_cat != "O" for ln in doc.lines):
                add("BR-O-12", "BT-151", detail=("With VAT category O all lines must use category O.", "Bei Steuerkategorie O müssen alle Positionen die Kategorie O nutzen."))


def _xrechnung(doc: Invoice, add: Callable) -> None:
    if not _has(doc.profile_id):
        add("PEPPOL-EN16931-R001", "BT-23")
    if not doc.payments:
        add("BR-DE-1", "BG-16")
    if not doc.seller.contact.present():
        add("BR-DE-2", "BG-6")
    else:
        if not _has(doc.seller.contact.name):
            add("BR-DE-5")
        if not _has(doc.seller.contact.phone):
            add("BR-DE-6")
        elif len(re.sub(r"\D", "", doc.seller.contact.phone)) < 3:
            add("BR-DE-27", "BT-42")
        if not _has(doc.seller.contact.email):
            add("BR-DE-7")
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", doc.seller.contact.email.strip()):
            add("BR-DE-28", "BT-43")
    if not _has(doc.seller.address.city):
        add("BR-DE-3")
    if not _has(doc.seller.address.postcode):
        add("BR-DE-4")
    if not _has(doc.buyer.address.city):
        add("BR-DE-8")
    if not _has(doc.buyer.address.postcode):
        add("BR-DE-9")
    if doc.delivery.present and doc.delivery.address.present():
        if not _has(doc.delivery.address.city):
            add("BR-DE-10")
        if not _has(doc.delivery.address.postcode):
            add("BR-DE-11")
    for vb in doc.vat:
        if vb.rate is None:
            add("BR-DE-14", "BG-23")
    if not _has(doc.buyer_reference):
        add("BR-DE-15")
    seller_ids = _has(doc.seller.vat_id) or _has(doc.seller.tax_id) or _has(doc.tax_rep.vat_id)
    if not seller_ids:
        for cat in ("S", "Z", "E", "AE", "K", "G", "L", "M"):
            if any(ln.vat_cat == cat for ln in doc.lines) or any(a.vat_cat == cat for a in doc.allowances + doc.charges):
                add("BR-DE-16", "BT-31", cat=cat)
                break
    if _has(doc.type_code) and doc.type_code not in codes.XRECHNUNG_TYPES:
        add("BR-DE-17", "BT-3", sev="warning", value=doc.type_code)
    terms = doc.payment_terms or ""
    lines_t = [t.strip() for t in re.split(r"\r?\n", terms)]
    if any(t.startswith("#") for t in lines_t):
        for t in lines_t:
            if t.startswith("#") and not re.fullmatch(r"#(SKONTO|VERZUG)#TAGE=\d+#PROZENT=\d+\.\d{2}(#BASISBETRAG=-?\d+\.\d{2})?#", t):
                add("BR-DE-18", "BT-20", value=t[:60])
        if not terms.rstrip(" \t").endswith(("\n", "\r")):
            add("BR-DE-18", "BT-20", value="the last line must end with a line break")
    for p in doc.payments:
        code = p.means_code
        if code == "58":
            for a in p.accounts:
                if _has(a.iban) and not codes.iban_ok(a.iban):
                    add("BR-DE-19", "BT-84", sev="warning", value=a.iban)
        if p.debited_iban and not codes.iban_ok(p.debited_iban):
            add("BR-DE-20", "BT-91", sev="warning", value=p.debited_iban)
        has_acc = any(_has(a.iban) for a in p.accounts)
        has_card = _has(p.card_id)
        has_mand = _has(p.mandate_id) or _has(p.debited_iban)
        if code in ("30", "58") and (has_card or has_mand):
            add("BR-DE-23", "BG-16", value=code)
        if code in ("48", "54", "55") and (not has_card or has_acc or has_mand):
            add("BR-DE-24", "BG-16", value=code)
        if code == "59" and (not has_mand or has_acc or has_card):
            add("BR-DE-25", "BG-16", value=code)
        if has_mand and not _has(doc.creditor_id):
            add("BR-DE-30", "BT-90")
        if has_mand and not _has(p.debited_iban):
            add("BR-DE-31", "BT-91")
    if doc.type_code == "384" and not doc.preceding:
        add("BR-DE-26", "BG-3", sev="warning")
    names = [a.filename for a in doc.attachments if a.filename]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        add("BR-DE-22", "BT-122", value=", ".join(dup))


def _plausibility(doc: Invoice, add: Callable) -> None:
    for bt, val in (("BT-31", doc.seller.vat_id), ("BT-48", doc.buyer.vat_id), ("BT-63", doc.tax_rep.vat_id)):
        if _has(val) and not codes.vat_id_shape_ok(val):
            add("PL-VATID", bt, sev="warning", value=val)
    ibans = [(a.iban, "BT-84") for p in doc.payments for a in p.accounts if _has(a.iban)]
    ibans += [(p.debited_iban, "BT-91") for p in doc.payments if _has(p.debited_iban)]
    for iban, bt in ibans:
        if not codes.iban_ok(iban):
            add("PL-IBAN", bt, sev="warning", value=iban)
    if doc.due_date and doc.issue_date and doc.due_date < doc.issue_date:
        add("PL-DUE", "BT-9", sev="warning", value=doc.due_date)
    if doc.lines and doc.seller.address.country == "DE" and not doc.delivery.date and not doc.period_start and not doc.period_end \
            and not all(ln.period_start for ln in doc.lines):
        add("PL-DELIVERY", "BT-72", sev="info")
    for idx, ln in enumerate(doc.lines, 1):
        if ln.quantity is not None and ln.price is not None and ln.net is not None:
            base = ln.price_base_qty if ln.price_base_qty not in (None, ZERO) else Decimal(1)
            gross = ln.quantity * ln.price / base
            adj = gross - sum((_d(a.amount) for a in ln.allowances), ZERO) + sum((_d(a.amount) for a in ln.charges), ZERO)
            if abs(q2(adj) - ln.net) > Decimal("0.01"):
                add("PL-LINE", "BT-131", sev="warning", line=ln.id or str(idx), have=ln.net, want=q2(adj))


def summarize(findings: List[Finding]) -> dict:
    errors = [f for f in findings if f.severity == "error"]
    warnings = [f for f in findings if f.severity == "warning"]
    infos = [f for f in findings if f.severity == "info"]
    return {"valid": not errors, "errors": len(errors), "warnings": len(warnings), "infos": len(infos)}
