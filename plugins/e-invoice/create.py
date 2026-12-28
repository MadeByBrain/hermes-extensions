"""Build an invoice from structured input: the plugin does the arithmetic, never invents tax or bank data."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from .model import (
    EN16931_ID, XRECHNUNG_ID, Address, AllowanceCharge, Contact, Delivery, Invoice, Line, Party, PayAccount, Payment,
    VatBreak, parse_iso_date, q2, to_decimal,
)
from .xmlio import EInvoiceError

PEPPOL_PROFILE = "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"  # BT-23; the XRechnung validator configuration also applies the Peppol rule that asks for it
FORMATS = ("xrechnung-ubl", "xrechnung-cii", "en16931-ubl", "en16931-cii")
TYPE_CODES = {"invoice": "380", "credit_note": "381", "corrected": "384", "partial": "326", "prepayment": "386"}

UNIT_ALIASES = {
    "piece": "C62", "pieces": "C62", "pcs": "C62", "pc": "C62", "unit": "C62", "stück": "C62", "stk": "C62", "stueck": "C62", "st": "C62",
    "hour": "HUR", "hours": "HUR", "h": "HUR", "std": "HUR", "stunde": "HUR", "stunden": "HUR",
    "day": "DAY", "days": "DAY", "tag": "DAY", "tage": "DAY", "month": "MON", "months": "MON", "monat": "MON", "monate": "MON",
    "year": "ANN", "jahr": "ANN", "week": "WEE", "woche": "WEE", "minute": "MIN", "min": "MIN",
    "kg": "KGM", "g": "GRM", "t": "TNE", "l": "LTR", "liter": "LTR", "m": "MTR", "meter": "MTR", "cm": "CMT", "km": "KMT", "m2": "MTK", "qm": "MTK", "m3": "MTQ",
    "kwh": "KWH", "lump sum": "LS", "pauschal": "LS", "pauschale": "LS", "set": "SET", "pack": "XPK", "packung": "XPK", "box": "XBX", "karton": "XBX",
}
DEFAULT_REASONS = {  # exemption wording when the caller gave none: neutral standard phrases, marked as defaults in the answer
    "AE": ("Reverse charge", "Steuerschuldnerschaft des Leistungsempfängers"),
    "K": ("Intra-community supply", "Innergemeinschaftliche Lieferung"),
    "G": ("Export outside the EU", "Ausfuhrlieferung in ein Drittland"),
    "O": ("Not subject to VAT", "Nicht steuerbar"),
}
DIRECT_DEBIT, CARD_PAYMENT = "59", ("48", "54", "55")
SMALL_BUSINESS_DE = "Kein Ausweis von Umsatzsteuer, da Kleinunternehmer gemäß § 19 UStG"
SMALL_BUSINESS_EN = "No VAT charged, small business exemption (section 19 UStG)"


def _dec(v: Any, label: str, missing: List[str]) -> Optional[Decimal]:
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise EInvoiceError("bad_input", "%s must be a number." % label)
    d = to_decimal(str(v).strip().replace(",", ".") if isinstance(v, str) else repr(v) if isinstance(v, float) else str(v))
    if d is None:
        raise EInvoiceError("bad_input", "%s: '%s' is not a plain decimal number." % (label, str(v)[:30]), "Send numbers like 19 or 19.5 without thousands separators.")
    return d


def _s(d: Any, key: str) -> str:
    v = d.get(key) if isinstance(d, dict) else None
    return "" if v is None else str(v).strip()


def _address(d: Any) -> Address:
    d = d if isinstance(d, dict) else {}
    return Address(street=_s(d, "street"), street2=_s(d, "street2"), city=_s(d, "city"), postcode=_s(d, "postcode"),
                   subdivision=_s(d, "subdivision"), country=_s(d, "country").upper())


def _party(d: Any, xrechnung: bool, who: str, missing: List[str]) -> Party:
    d = d if isinstance(d, dict) else {}
    p = Party(present=True, name=_s(d, "name"), trading_name=_s(d, "trading_name"), legal_id=_s(d, "legal_id"), legal_id_scheme=_s(d, "legal_id_scheme"),
              legal_info=_s(d, "legal_info"), vat_id=_s(d, "vat_id").replace(" ", ""), tax_id=_s(d, "tax_number"),
              address=_address(d), contact=Contact(name=_s(d, "contact_name"), phone=_s(d, "phone"), email=_s(d, "email")))
    if _s(d, "id"):
        p.ids.append((_s(d, "id"), _s(d, "id_scheme")))
    ep = _s(d, "endpoint_id")
    if ep:
        p.endpoint, p.endpoint_scheme = ep, _s(d, "endpoint_scheme")
    elif _s(d, "email"):
        p.endpoint, p.endpoint_scheme = _s(d, "email"), "EM"
    return p


def _unit(raw: str) -> str:
    key = raw.strip()
    return UNIT_ALIASES.get(key.lower(), key)


def build(spec: Dict[str, Any], seller_default: Optional[Dict[str, Any]], lang: str = "en") -> Tuple[Invoice, List[str]]:
    """Return (invoice, defaults_used). Raises EInvoiceError('missing_fields') with the list of missing items."""
    if not isinstance(spec, dict):
        raise EInvoiceError("bad_input", "The invoice data must be an object.")
    missing: List[str] = []
    defaults: List[str] = []
    fmt = _s(spec, "format") or "xrechnung-ubl"
    if fmt not in FORMATS:
        raise EInvoiceError("bad_input", "format must be one of: %s." % ", ".join(FORMATS))
    xr = fmt.startswith("xrechnung")
    doc = Invoice(syntax="ubl" if fmt.endswith("ubl") else "cii")
    kind = _s(spec, "type") or "invoice"
    code = _s(spec, "type_code") or TYPE_CODES.get(kind, "")
    if not code:
        raise EInvoiceError("bad_input", "type must be one of: %s (or give type_code)." % ", ".join(TYPE_CODES))
    doc.type_code = code
    doc.kind = "CreditNote" if (doc.syntax == "ubl" and code in ("381", "396", "261", "262")) else "Invoice"
    doc.customization = XRECHNUNG_ID if xr else EN16931_ID
    doc.profile_id = _s(spec, "profile_id") or (PEPPOL_PROFILE if xr else "")
    doc.number = _s(spec, "number")
    if not doc.number:
        missing.append("number (the invoice number)")
    doc.issue_date = parse_iso_date(_s(spec, "issue_date")) or ""
    if not doc.issue_date:
        missing.append("issue_date (YYYY-MM-DD)")
    if _s(spec, "due_date"):
        doc.due_date = parse_iso_date(_s(spec, "due_date")) or ""
        if not doc.due_date:
            raise EInvoiceError("bad_input", "due_date must be a valid date (YYYY-MM-DD).")
    doc.currency = (_s(spec, "currency") or "").upper()
    if not doc.currency:
        doc.currency = "EUR"
        defaults.append("currency=EUR")
    if _s(spec, "note"):
        doc.notes.append(_s(spec, "note"))
    doc.buyer_reference = _s(spec, "buyer_reference")
    doc.order_ref, doc.contract_ref, doc.project_ref = _s(spec, "order_reference"), _s(spec, "contract_reference"), _s(spec, "project_reference")
    doc.buyer_accounting_ref = _s(spec, "buyer_accounting_reference")
    pre = spec.get("preceding_invoice")
    if isinstance(pre, dict) and _s(pre, "number"):
        doc.preceding.append((_s(pre, "number"), parse_iso_date(_s(pre, "date")) or ""))
    elif code == "384":
        missing.append("preceding_invoice.number (a corrected invoice must name the invoice it corrects)")
    per = spec.get("period") if isinstance(spec.get("period"), dict) else {}
    doc.period_start = parse_iso_date(_s(per, "start")) or ""
    doc.period_end = parse_iso_date(_s(per, "end")) or ""
    if (_s(per, "start") and not doc.period_start) or (_s(per, "end") and not doc.period_end):
        raise EInvoiceError("bad_input", "period.start and period.end must be valid dates (YYYY-MM-DD).")

    merged_seller = dict(seller_default or {})
    if isinstance(spec.get("seller"), dict):
        merged_seller.update({k: v for k, v in spec["seller"].items() if v not in (None, "")})
    doc.seller = _party(merged_seller, xr, "seller", missing)
    doc.buyer = _party(spec.get("buyer"), xr, "buyer", missing)
    if not merged_seller:
        missing.append("seller (name, address, country, VAT id or tax number; or set the plugin setting 'seller')")
    else:
        for key, label in (("name", "seller.name"), ("city", "seller.city"), ("postcode", "seller.postcode"), ("country", "seller.country (2 letters)")):
            if not (doc.seller.name if key == "name" else getattr(doc.seller.address, key)):
                missing.append(label)
    for key, label in (("name", "buyer.name"), ("country", "buyer.country (2 letters)")):
        if not (doc.buyer.name if key == "name" else getattr(doc.buyer.address, key)):
            missing.append(label)
    if xr:
        for key, label in (("city", "buyer.city"), ("postcode", "buyer.postcode")):
            if not getattr(doc.buyer.address, key):
                missing.append(label)
        if not doc.seller.contact.name:
            missing.append("seller.contact_name (XRechnung needs a contact person)")
        if not doc.seller.contact.phone:
            missing.append("seller.phone")
        if not doc.seller.contact.email:
            missing.append("seller.email")
        if not doc.buyer_reference:
            missing.append("buyer_reference (for public buyers the Leitweg-ID; otherwise a reference the buyer gave you)")
        if not doc.buyer.endpoint:
            doc.buyer.endpoint, doc.buyer.endpoint_scheme = _s(spec.get("buyer"), "email"), "EM"
            if not doc.buyer.endpoint:
                missing.append("buyer.email or buyer.endpoint_id (electronic address of the buyer)")
    d = spec.get("delivery")
    dl = Delivery()
    if isinstance(d, dict):
        dl = Delivery(present=True, name=_s(d, "name"), date=parse_iso_date(_s(d, "date")) or "", address=_address(d.get("address") or {}))
        if _s(d, "date") and not dl.date:
            raise EInvoiceError("bad_input", "delivery.date must be a valid date (YYYY-MM-DD).")
    doc.delivery = dl

    # ---- lines
    raw_lines = spec.get("lines")
    if not isinstance(raw_lines, list) or not raw_lines:
        missing.append("lines (at least one: name, quantity, unit, unit_price, vat_category/vat_rate)")
        raw_lines = []
    small = bool(spec.get("small_business"))
    reasons = dict(spec.get("vat_exemption_reasons") or {})
    for i, rl in enumerate(raw_lines, 1):
        rl = rl if isinstance(rl, dict) else {}
        tag = "lines[%d]" % i
        ln = Line(id=_s(rl, "id") or str(i), name=_s(rl, "name"), description=_s(rl, "description"), note=_s(rl, "note"),
                  seller_item_id=_s(rl, "seller_item_id"), buyer_item_id=_s(rl, "buyer_item_id"),
                  period_start=parse_iso_date(_s(rl, "period_start")) or "", period_end=parse_iso_date(_s(rl, "period_end")) or "")
        if not ln.name:
            missing.append(tag + ".name")
        ln.quantity = _dec(rl.get("quantity"), tag + ".quantity", missing)
        if ln.quantity is None:
            missing.append(tag + ".quantity")
        if not _s(rl, "unit"):
            missing.append(tag + ".unit (for example piece, hour, day, month, kg or a UN/ECE code like C62)")
        ln.unit = _unit(_s(rl, "unit"))
        ln.price = _dec(rl.get("unit_price"), tag + ".unit_price", missing)
        if ln.price is None:
            missing.append(tag + ".unit_price (net, without VAT)")
        cat = _s(rl, "vat_category").upper()
        rate = _dec(rl.get("vat_rate"), tag + ".vat_rate", missing)
        if not cat:
            if rate is not None and rate > 0:
                cat = "S"
            else:
                missing.append(tag + ".vat_category (S, Z, E, AE, K, G or O) or vat_rate")
        if cat == "S" and rate is None:
            missing.append(tag + ".vat_rate (for example 19 or 7)")
        if cat in ("Z", "E", "AE", "K", "G"):
            rate = Decimal(0)
        if cat == "O":
            rate = None
        if cat == "E" and small and not reasons.get("E"):
            reasons["E"] = SMALL_BUSINESS_DE if lang == "de" else SMALL_BUSINESS_EN
            defaults.append("exemption reason for E = small business text")
        ln.vat_cat, ln.vat_rate = cat, rate
        if ln.period_start and not ln.period_end or ln.period_end and not ln.period_start:
            pass
        disc_pct = _dec(rl.get("discount_percent"), tag + ".discount_percent", missing)
        disc_amt = _dec(rl.get("discount_amount"), tag + ".discount_amount", missing)
        if ln.quantity is not None and ln.price is not None:
            gross = ln.quantity * ln.price
            net = q2(gross)
            if disc_pct is not None or disc_amt is not None:
                amount = q2(gross * disc_pct / 100) if disc_pct is not None else q2(disc_amt)
                ln.allowances.append(AllowanceCharge(is_charge=False, amount=amount, base=q2(gross) if disc_pct is not None else None, percent=disc_pct,
                                                     reason=_s(rl, "discount_reason") or ("Rabatt" if lang == "de" else "Discount")))
                net = q2(gross) - amount
            ln.net = net
        doc.lines.append(ln)
    # ---- document allowances and charges
    for key, is_charge in (("allowances", False), ("charges", True)):
        for j, ra in enumerate(spec.get(key) or [], 1):
            ra = ra if isinstance(ra, dict) else {}
            tag = "%s[%d]" % (key, j)
            cat = _s(ra, "vat_category").upper()
            if not cat:
                cats = {ln.vat_cat for ln in doc.lines}
                if len(cats) == 1:
                    cat = next(iter(cats))
                else:
                    missing.append(tag + ".vat_category")
            rate = _dec(ra.get("vat_rate"), tag + ".vat_rate", missing)
            if rate is None and cat == "S":
                rates = {ln.vat_rate for ln in doc.lines if ln.vat_cat == "S"}
                if len(rates) == 1:
                    rate = next(iter(rates))
                else:
                    missing.append(tag + ".vat_rate")
            if cat in ("Z", "E", "AE", "K", "G"):
                rate = Decimal(0)
            if cat == "O":
                rate = None
            amount = _dec(ra.get("amount"), tag + ".amount", missing)
            pct = _dec(ra.get("percent"), tag + ".percent", missing)
            base = None
            if amount is None and pct is not None:
                base = q2(sum((ln.net or Decimal(0) for ln in doc.lines if ln.vat_cat == cat and (ln.vat_rate or Decimal(0)) == (rate or Decimal(0))), Decimal(0)))
                amount = q2(base * pct / 100)
            if amount is None:
                missing.append(tag + ".amount or percent")
            reason = _s(ra, "reason")
            if not reason:
                reason = ("Zuschlag" if is_charge else "Nachlass") if lang == "de" else ("Charge" if is_charge else "Allowance")
            ac = AllowanceCharge(is_charge=is_charge, amount=amount, base=base, percent=pct if base is not None else None, reason=reason, vat_cat=cat, vat_rate=rate)
            (doc.charges if is_charge else doc.allowances).append(ac)

    # ---- missing data stops here; nothing is guessed
    if missing:
        err = EInvoiceError("missing_fields", "Required information is missing: %s." % "; ".join(missing),
                            "Ask the user for the missing items. Do not invent tax numbers, VAT ids, IBANs or Leitweg-IDs.")
        err.missing = missing  # type: ignore[attr-defined]
        raise err

    # ---- VAT breakdown and totals
    groups: Dict[Tuple[str, Optional[Decimal]], Decimal] = {}
    for ln in doc.lines:
        key = (ln.vat_cat, ln.vat_rate)
        groups[key] = groups.get(key, Decimal(0)) + (ln.net or Decimal(0))
    for ac in doc.allowances:
        groups[(ac.vat_cat, ac.vat_rate)] = groups.get((ac.vat_cat, ac.vat_rate), Decimal(0)) - (ac.amount or Decimal(0))
    for ac in doc.charges:
        groups[(ac.vat_cat, ac.vat_rate)] = groups.get((ac.vat_cat, ac.vat_rate), Decimal(0)) + (ac.amount or Decimal(0))
    for (cat, rate), taxable in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] if kv[0][1] is not None else Decimal(-1))):
        tax = q2(taxable * rate / 100) if rate is not None else Decimal(0)
        vb = VatBreak(category=cat, rate=rate if rate is not None else Decimal(0), taxable=q2(taxable), tax=tax)  # XRechnung wants a rate (0) at breakdown level also for category O
        if cat in reasons or cat in DEFAULT_REASONS and cat != "E":
            text = reasons.get(cat)
            if not text and cat in DEFAULT_REASONS:
                text = DEFAULT_REASONS[cat][1 if lang == "de" else 0]
                defaults.append("exemption reason for %s = standard phrase" % cat)
            vb.reason = text or ""
        if cat == "E" and not vb.reason:
            missing.append("vat_exemption_reasons.E (the reason for the VAT exemption), or small_business: true")
        if _s(spec.get("vat_exemption_codes") or {}, cat):
            vb.reason_code = _s(spec["vat_exemption_codes"], cat)
        doc.vat.append(vb)
    if missing:
        err = EInvoiceError("missing_fields", "Required information is missing: %s." % "; ".join(missing), "Ask the user for the missing items.")
        err.missing = missing  # type: ignore[attr-defined]
        raise err
    t = doc.totals
    t.lines = sum((ln.net or Decimal(0) for ln in doc.lines), Decimal(0))
    t.allowances = sum((a.amount or Decimal(0) for a in doc.allowances), Decimal(0)) if doc.allowances else None
    t.charges = sum((a.amount or Decimal(0) for a in doc.charges), Decimal(0)) if doc.charges else None
    t.net = t.lines - (t.allowances or Decimal(0)) + (t.charges or Decimal(0))
    t.vat = sum((v.tax or Decimal(0) for v in doc.vat), Decimal(0))
    t.gross = t.net + t.vat
    prepaid = _dec(spec.get("prepaid_amount"), "prepaid_amount", missing)
    t.prepaid = q2(prepaid) if prepaid is not None else None
    t.payable = t.gross - (t.prepaid or Decimal(0))

    # ---- payment (the caller supplies bank data; it is never guessed)
    pay = spec.get("payment") if isinstance(spec.get("payment"), dict) else {}
    means = _s(pay, "means_code") or ("58" if _s(pay, "iban") else "")
    if means:
        p = Payment(means_code=means, remittance=_s(pay, "reference"))
        if means == DIRECT_DEBIT:          # the buyer's account is debited, the seller's own IBAN must not appear
            p.mandate_id = _s(pay, "mandate_reference")
            p.debited_iban = re.sub(r"\s+", "", _s(pay, "debtor_iban")).upper()
            doc.creditor_id = re.sub(r"\s+", "", _s(pay, "creditor_id")).upper()
            for key, value, label in (("mandate_reference", p.mandate_id, "the SEPA mandate reference"),
                                      ("creditor_id", doc.creditor_id, "the seller's SEPA creditor identifier"),
                                      ("debtor_iban", p.debited_iban, "the buyer's IBAN that is debited")):
                if not value and xr:
                    missing.append("payment.%s (%s)" % (key, label))
        elif means in CARD_PAYMENT:
            digits = re.sub(r"\D", "", _s(pay, "card_last_digits"))
            p.card_id, p.card_holder = digits[-4:], _s(pay, "card_holder")     # never the whole card number
            if len(digits) < 4 and xr:
                missing.append("payment.card_last_digits (the last four digits of the card, never the whole number)")
        elif _s(pay, "iban"):
            p.accounts.append(PayAccount(iban=re.sub(r"\s+", "", _s(pay, "iban")).upper(), name=_s(pay, "account_name"), bic=_s(pay, "bic")))
        doc.payments.append(p)
    elif xr or t.payable > 0:
        missing.append("payment.iban (and optionally payment.bic, payment.account_name) or payment.means_code")
    terms = _s(pay, "terms")
    sk = pay.get("skonto") if isinstance(pay.get("skonto"), dict) else None
    lines_terms: List[str] = [terms] if terms else []
    if sk:
        days, pct = _dec(sk.get("days"), "payment.skonto.days", missing), _dec(sk.get("percent"), "payment.skonto.percent", missing)
        if days is None or pct is None:
            missing.append("payment.skonto.days and payment.skonto.percent")
        else:
            lines_terms.append("#SKONTO#TAGE=%d#PROZENT=%s#" % (int(days), format(q2(pct), "f")))
    doc.payment_terms = ("\n".join(lines_terms) + "\n") if sk else "\n".join(lines_terms)
    if t.payable > 0 and not doc.due_date and not doc.payment_terms:
        missing.append("due_date or payment.terms (a positive amount needs one of them)")
    if not (doc.seller.ids or doc.seller.legal_id or doc.seller.vat_id):
        if doc.seller.tax_id:
            doc.seller.ids.append((doc.seller.tax_id, ""))  # EN 16931 wants one seller identifier (BT-29/30/31); the tax number the caller gave serves as BT-29
            defaults.append("seller identifier (BT-29) = tax number")
        else:
            missing.append("seller.legal_id or seller.id or seller.vat_id (EN 16931 needs one seller identifier)")
    if xr and not (doc.seller.vat_id or doc.seller.tax_id) and any(ln.vat_cat != "O" for ln in doc.lines):
        missing.append("seller.vat_id or seller.tax_number (the plugin never guesses them)")
    if any(ln.vat_cat == "K" for ln in doc.lines):
        if not doc.delivery.address.country:
            doc.delivery.present = True
            doc.delivery.address.country = doc.buyer.address.country
            defaults.append("delivery country = buyer country")
        if not (doc.delivery.date or doc.period_start or doc.period_end):
            missing.append("delivery.date or period (an intra-community supply needs the delivery date)")
    if missing:
        err = EInvoiceError("missing_fields", "Required information is missing: %s." % "; ".join(missing), "Ask the user for the missing items.")
        err.missing = missing  # type: ignore[attr-defined]
        raise err
    return doc, defaults
