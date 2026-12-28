"""Safe XML loading and PDF attachment extraction (standard library only)."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zlib
from typing import List, Optional, Tuple

ROOTS = ("CrossIndustryInvoice", "Invoice", "CreditNote", "CrossIndustryDocument")


class EInvoiceError(Exception):
    """A user-facing problem. error_type is a short machine readable string."""

    def __init__(self, error_type: str, message: str, next_step: str = ""):
        super().__init__(message)
        self.error_type = error_type
        self.message = message
        self.next_step = next_step


def _decode_for_scan(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="ignore")
    if data[:3] == b"\xef\xbb\xbf":
        return data[3:].decode("utf-8", errors="ignore")
    if data[:4] in (b"<\x00?\x00", b"<\x00!\x00"):
        return data.decode("utf-16-le", errors="ignore")
    if data[:4] in (b"\x00<\x00?", b"\x00<\x00!"):
        return data.decode("utf-16-be", errors="ignore")
    return data.decode("latin-1")


def parse_xml_bytes(data: bytes, max_bytes: int) -> ET.Element:
    """Parse XML after refusing DOCTYPE and ENTITY declarations. No network, no entities."""
    if len(data) > max_bytes:
        raise EInvoiceError("too_large", "The XML is larger than the limit of %d MB." % (max_bytes // (1024 * 1024)),
                            "Raise the setting max_file_mb or use a smaller file.")
    text = _decode_for_scan(data)
    low = text.lower()
    if "<!doctype" in low or "<!entity" in low:
        raise EInvoiceError("unsafe_xml", "The XML contains a DOCTYPE or ENTITY declaration. E-invoices never need one, so the file was not parsed.",
                            "Ask the sender for a plain XML invoice without a DOCTYPE.")
    try:
        parser = ET.XMLParser()
        parser.feed(data)
        root = parser.close()
    except ET.ParseError as exc:
        raise EInvoiceError("xml_syntax", "The file is not well-formed XML: %s" % exc,
                            "Open the file in a text editor to see whether it is cut off or not XML at all.")
    except Exception as exc:  # noqa: BLE001
        raise EInvoiceError("xml_syntax", "The file could not be parsed as XML: %s" % type(exc).__name__)
    return root


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


# ----------------------------------------------------------------------------- PDF

_STREAM = re.compile(rb"stream\r?\n")


def _inflate(raw: bytes, limit: int) -> Optional[bytes]:
    d = zlib.decompressobj()
    try:
        out = d.decompress(raw, limit + 1)
    except zlib.error:
        try:
            d = zlib.decompressobj(-15)
            out = d.decompress(raw[2:], limit + 1)
        except zlib.error:
            return None
    if len(out) > limit:
        return None
    return out


def _looks_like_invoice(blob: bytes) -> Optional[str]:
    head = blob[:4096].lstrip(b"\xef\xbb\xbf \t\r\n")
    if not head.startswith((b"<?xml", b"<")):
        return None
    m = re.search(rb"<(?:[A-Za-z0-9_.-]+:)?(CrossIndustryInvoice|CrossIndustryDocument|Invoice|CreditNote)[\s>]", blob[:20000])
    return m.group(1).decode() if m else None


def extract_pdf_xml(data: bytes, max_bytes: int) -> Tuple[Optional[bytes], str]:
    """Find an embedded e-invoice XML in a PDF without a PDF library.

    Returns (xml_bytes or None, reason). reason is "" on success, else one of
    "encrypted", "not_pdf", "no_xml".
    """
    if not data.startswith(b"%PDF"):
        return None, "not_pdf"
    if re.search(rb"/Encrypt\s", data[-4096:]) or re.search(rb"/Encrypt\s*\d", data[-65536:]):
        return None, "encrypted"
    found: List[Tuple[int, bytes]] = []
    pos = 0
    count = 0
    while True:
        m = _STREAM.search(data, pos)
        if not m:
            break
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            break
        pos = end + 9
        count += 1
        if count > 20000:
            break
        # dictionary text before "stream"
        dict_start = data.rfind(b"obj", max(0, m.start() - 600), m.start())
        dtext = data[dict_start if dict_start >= 0 else max(0, m.start() - 300):m.start()]
        body = data[start:end]
        if b"/FlateDecode" in dtext or b"/Fl" in dtext:
            blob = _inflate(body.rstrip(b"\r\n"), max_bytes)
        elif b"/Filter" in dtext:
            blob = None
        else:
            blob = body if len(body) <= max_bytes else None
        if blob is None:
            continue
        kind = _looks_like_invoice(blob)
        if kind:
            rank = 0 if kind in ("CrossIndustryInvoice", "Invoice", "CreditNote") else 1
            found.append((rank, blob))
    if not found:
        return None, "no_xml"
    found.sort(key=lambda t: t[0])
    return found[0][1], ""
