"""Service layer shared by the tools, the CLI and the slash command. Every function returns a JSON-able dict."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from . import create as create_mod
from . import rules, view, writers
from .model import Invoice, fmt_amount
from .parse import parse_root
from .xmlio import EInvoiceError, extract_pdf_xml, parse_xml_bytes

PLUGIN_ID = "e-invoice"
MAX_FINDINGS = 120
DEFAULT_MAX_MB = 20


def hermes_home() -> Path:
    return Path(os.environ.get("HERMES_HOME") or (Path.home() / ".hermes"))


def default_out_dir() -> Path:
    return hermes_home() / "plugin-data" / PLUGIN_ID / "out"


def err(exc: EInvoiceError, **extra) -> Dict[str, Any]:
    d = {"ok": False, "error": exc.message, "error_type": exc.error_type}
    if exc.next_step:
        d["next_step"] = exc.next_step
    d.update(extra)
    return d


def fail(error_type: str, message: str, next_step: str = "") -> Dict[str, Any]:
    d = {"ok": False, "error": message, "error_type": error_type}
    if next_step:
        d["next_step"] = next_step
    return d


def resolve_lang(setting: str, doc: Optional[Invoice]) -> str:
    s = (setting or "auto").lower()
    if s in ("en", "de"):
        return s
    if doc is not None:
        if doc.seller.address.country == "DE" or doc.buyer.address.country == "DE" or doc.is_xrechnung():
            return "de"
    return "en"


def format_label(doc: Invoice) -> str:
    c = doc.customization
    syn = "UBL" if doc.syntax == "ubl" else "CII"
    low = c.lower()
    if c.startswith("urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"):
        extra = " extension" if "extension" in low else ""
        return "XRechnung 3.0%s (%s)" % (extra, syn)
    if "xrechnung" in low:
        return "XRechnung (other version) (%s)" % syn
    if "peppol.eu:2017:poacc:billing:3.0" in low:
        return "Peppol BIS Billing 3.0 (%s)" % syn
    if "factur-x.eu" in low or "zugferd" in low:
        prof = low.rsplit(":", 1)[-1]
        names = {"minimum": "MINIMUM", "basicwl": "BASIC WL", "basic": "BASIC", "en16931": "EN 16931", "extended": "EXTENDED"}
        return "ZUGFeRD / Factur-X %s (CII)" % names.get(prof, prof.upper())
    if c == "urn:cen.eu:en16931:2017":
        return "EN 16931 (%s)" % syn
    return "%s e-invoice (%s)" % ("Unknown" if not c else "Other", syn)


def load(path: str = "", xml: str = "", max_bytes: int = DEFAULT_MAX_MB * 1024 * 1024) -> Tuple[Invoice, Dict[str, Any], bytes]:
    """Read from a file path or inline XML text. Returns (invoice, meta, xml_bytes)."""
    meta: Dict[str, Any] = {}
    if xml and not path:
        data = xml.encode("utf-8")
        meta["source"] = "inline"
    else:
        if not path:
            raise EInvoiceError("missing_input", "Give a file path (.xml or .pdf) or the XML text.", "Ask the user for the invoice file.")
        p = Path(path).expanduser()
        try:
            p = p.resolve()
        except OSError:
            raise EInvoiceError("file_not_found", "The path could not be resolved.")
        if p.suffix.lower() not in (".xml", ".pdf"):
            raise EInvoiceError("bad_extension", "Only .xml and .pdf files are read.", "Give the path of an XML invoice or a ZUGFeRD/Factur-X PDF.")
        if not p.is_file():
            raise EInvoiceError("file_not_found", "No such file: %s" % p.name, "Check the path with the user.")
        if p.stat().st_size > max_bytes:
            raise EInvoiceError("too_large", "The file is larger than %d MB." % (max_bytes // (1024 * 1024)), "Raise the setting max_file_mb if the file is trusted.")
        data = p.read_bytes()
        meta["source"] = "pdf" if p.suffix.lower() == ".pdf" else "xml"
        meta["file"] = p.name
        if meta["source"] == "pdf":
            blob, reason = extract_pdf_xml(data, max_bytes)
            if blob is None:
                msgs = {
                    "encrypted": ("pdf_encrypted", "The PDF is encrypted, so an embedded e-invoice cannot be read."),
                    "not_pdf": ("not_pdf", "The file does not start like a PDF."),
                    "no_xml": ("no_embedded_xml", "This is a normal PDF without an embedded e-invoice XML. It is not an e-invoice (no ZUGFeRD/Factur-X data inside)."),
                }
                et, msg = msgs[reason]
                raise EInvoiceError(et, msg, "Ask the sender for an XRechnung (XML) or a ZUGFeRD/Factur-X PDF." if reason == "no_xml" else "")
            data = blob
            meta["embedded_xml_bytes"] = len(blob)
    root = parse_xml_bytes(data, max_bytes)
    return parse_root(root), meta, data


def summary_text(doc: Invoice, lang: str) -> str:
    cur = doc.currency
    t = doc.totals
    de = lang == "de"
    kind = {"380": "Rechnung", "381": "Gutschrift", "384": "Korrekturrechnung", "389": "Selbst ausgestellte Rechnung", "326": "Teilrechnung", "875": "Teilrechnung (Bau)",
            "876": "Teilschlussrechnung (Bau)", "877": "Schlussrechnung (Bau)", "386": "Vorauszahlungsrechnung"}.get(doc.type_code, "Dokument") if de else \
        {"380": "invoice", "381": "credit note", "384": "corrected invoice", "389": "self-billed invoice", "326": "partial invoice", "386": "prepayment invoice"}.get(doc.type_code, "document")
    sell = doc.seller.name or "?"
    buy = doc.buyer.name or "?"
    parts = []
    parts.append(("%s %s vom %s (%s)." if de else "%s %s dated %s (%s).") % (kind.capitalize() if not de else kind, doc.number or "?", doc.issue_date or "?", format_label(doc)))
    parts.append(("Von %s%s an %s%s." if de else "From %s%s to %s%s.") % (
        sell, (", " + doc.seller.address.city) if doc.seller.address.city else "", buy, (", " + doc.buyer.address.city) if doc.buyer.address.city else ""))
    if t.net is not None and t.gross is not None:
        parts.append(("Netto %s, USt %s, brutto %s %s." if de else "Net %s, VAT %s, gross %s %s.") % (
            fmt_amount(t.net), fmt_amount(t.vat) if t.vat is not None else "0.00", fmt_amount(t.gross), cur))
    if t.payable is not None:
        parts.append(("Zahlbetrag %s %s%s." if de else "Amount due %s %s%s.") % (fmt_amount(t.payable), cur, ((", fällig am " if de else ", due ") + doc.due_date) if doc.due_date else ""))
    if doc.lines:
        parts.append(("%d Position(en)." if de else "%d line(s).") % len(doc.lines))
    if doc.cii_profile:
        parts.append(("Profil %s ohne Positionen." if de else "Profile %s has no lines.") % doc.cii_profile)
    return " ".join(parts)


def read_result(path: str = "", xml: str = "", max_bytes: int = DEFAULT_MAX_MB * 1024 * 1024, language: str = "auto") -> Dict[str, Any]:
    try:
        doc, meta, _ = load(path, xml, max_bytes)
    except EInvoiceError as exc:
        return err(exc)
    lang = resolve_lang(language, doc)
    out = {"ok": True, "format": format_label(doc), "syntax": doc.syntax, "document": doc.kind, "summary": summary_text(doc, lang), "invoice": doc.to_dict()}
    out.update(meta)
    if doc.cii_profile:
        out["note"] = "Profile %s has no invoice lines." % doc.cii_profile
    if doc.issues:
        out["read_issues"] = [t for _, t in doc.issues][:10]
    return out


def check_result(path: str = "", xml: str = "", max_bytes: int = DEFAULT_MAX_MB * 1024 * 1024, language: str = "auto") -> Dict[str, Any]:
    try:
        doc, meta, _ = load(path, xml, max_bytes)
    except EInvoiceError as exc:
        return err(exc)
    lang = resolve_lang(language, doc)
    found = rules.check(doc)
    order = {"error": 0, "warning": 1, "info": 2}
    found.sort(key=lambda f: (order[f.severity], f.rule))
    s = rules.summarize(found)
    items = [f.as_dict(lang) for f in found[:MAX_FINDINGS]]
    out = {"ok": True, "language": lang, "valid": s["valid"], "counts": {"errors": s["errors"], "warnings": s["warnings"], "infos": s["infos"]}, "format": format_label(doc),
           "findings": items,
           "coverage": "EN 16931 business rules (BR-*, BR-CO-*, BR-DEC-*, VAT category rules), XRechnung rules BR-DE-* when the document is an XRechnung, and plausibility checks. "
                       "Not the official validator: no XML schema validation, no Peppol rules, no full code lists. For a binding result use the KoSIT validator."}
    if len(found) > MAX_FINDINGS:
        out["truncated"] = len(found) - MAX_FINDINGS
    out.update(meta)
    return out


def check_file(path: str, max_bytes: int = DEFAULT_MAX_MB * 1024 * 1024) -> Dict[str, Any]:
    """Used by the comparison scripts: findings with rule ids."""
    r = check_result(path=path, max_bytes=max_bytes)
    return r


def view_result(path: str = "", xml: str = "", out_dir: str = "", max_bytes: int = DEFAULT_MAX_MB * 1024 * 1024, language: str = "auto") -> Dict[str, Any]:
    try:
        doc, meta, _ = load(path, xml, max_bytes)
    except EInvoiceError as exc:
        return err(exc)
    lang = resolve_lang(language, doc)
    found = rules.check(doc)
    html = view.render_html(doc, found, lang, format_label(doc))
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(meta.get("file", "") or doc.number or "invoice").stem)[:60] or "invoice"
    try:
        target = write_unique(Path(out_dir).expanduser() if out_dir else default_out_dir(), stem, ".html", html)
    except OSError as exc:
        return fail("write_failed", "The HTML file could not be written: %s" % exc.strerror)
    return {"ok": True, "html_path": str(target), "summary": summary_text(doc, lang), "next_step": "Open the file in a browser, or print it."}


def write_unique(directory: Path, stem: str, ext: str, content: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for n in range(0, 1000):
        name = "%s%s%s" % (stem, "" if n == 0 else "-%d" % (n + 1), ext)
        target = directory / name
        try:
            with open(target, "x", encoding="utf-8") as fh:
                fh.write(content)
            return target
        except FileExistsError:
            continue
    raise OSError(17, "too many files with the same name")


def create_result(spec: Dict[str, Any], seller_default: Optional[Dict[str, Any]] = None, out_dir: str = "", language: str = "auto") -> Dict[str, Any]:
    try:
        probe_country = ((spec.get("seller") or {}).get("country") or (seller_default or {}).get("country") or "").upper() if isinstance(spec, dict) else ""
        lang = "de" if (language == "de" or (language == "auto" and probe_country == "DE")) else "en"
        doc, defaults = create_mod.build(spec, seller_default, lang)
    except EInvoiceError as exc:
        extra = {"missing": getattr(exc, "missing", None)} if getattr(exc, "missing", None) else {}
        return err(exc, **extra)
    fmt = (spec.get("format") or "xrechnung-ubl")
    xml_text = writers.to_ubl(doc) if doc.syntax == "ubl" else writers.to_cii(doc)
    # self check: read the written XML back and run the rules; nothing is saved when it fails
    try:
        back = parse_root(parse_xml_bytes(xml_text.encode("utf-8"), 50 * 1024 * 1024))
    except EInvoiceError as exc:  # pragma: no cover - would be a writer bug
        return fail("self_check_failed", "The generated XML could not be read back: %s" % exc.message)
    found = rules.check(back)
    errors = [f for f in found if f.severity == "error"]
    if errors:
        return {"ok": False, "error": "The invoice would not pass the plugin's own check, so no file was written.", "error_type": "self_check_failed",
                "findings": [f.as_dict(lang) for f in errors[:30]],
                "next_step": "Fix the listed items in the input data (or ask the user) and call einvoice_create again."}
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", str(spec.get("file_name") or ("%s-%s" % (fmt, doc.number))))[:80] or "invoice"
    try:
        target = write_unique(Path(out_dir).expanduser() if out_dir else default_out_dir(), stem, ".xml", xml_text)
    except OSError as exc:
        return fail("write_failed", "The XML file could not be written: %s" % exc.strerror)
    warns = [f.as_dict(lang) for f in found if f.severity != "error"]
    return {"ok": True, "language": lang, "path": str(target), "format": format_label(back), "document": back.kind, "number": doc.number,
            "totals": {"net": fmt_amount(doc.totals.net), "vat": fmt_amount(doc.totals.vat), "gross": fmt_amount(doc.totals.gross), "payable": fmt_amount(doc.totals.payable),
                       "currency": doc.currency},
            "defaults_used": defaults, "warnings": warns[:20],
            "next_step": "Tell the user the file path and the totals. For binding use, validate the file with the official KoSIT validator before sending."}
