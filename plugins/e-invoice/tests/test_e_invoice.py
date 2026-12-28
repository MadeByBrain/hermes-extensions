"""Offline tests for the e-invoice plugin. No network, no model, only invented parties.

Run:  python -m unittest discover -s tests -v      (from the plugin folder; Python 3.9+)
"""
from __future__ import annotations

import atexit
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
import zlib
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(tempfile.mkdtemp(prefix="e-invoice-test-"))
atexit.register(shutil.rmtree, HOME, True)
os.environ["HERMES_HOME"] = str(HOME)

_spec = importlib.util.spec_from_file_location("e_invoice_plugin", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
plugin = importlib.util.module_from_spec(_spec)
sys.modules["e_invoice_plugin"] = plugin
_spec.loader.exec_module(plugin)
from e_invoice_plugin import codes, create, messages, model, parse, rules, schemas, service, tools, view, writers, xmlio  # noqa: E402

SELLER = {"name": "Probe Werkstatt GmbH", "street": "Teststrasse 1", "postcode": "10115", "city": "Berlin", "country": "DE", "vat_id": "DE123456789",
          "tax_number": "12/345/67890", "contact_name": "Erika Probe", "phone": "+49 30 1234567", "email": "rechnung@probe.example"}
BUYER = {"name": "Test Handel AG", "street": "Hauptweg 5", "postcode": "80331", "city": "Muenchen", "country": "DE", "email": "einkauf@test-handel.example"}
IBAN = "DE02120300000000202051"


def spec(**kw):
    d = {"number": "T-1", "issue_date": "2027-01-15", "due_date": "2027-02-14", "buyer_reference": "04011000-12345-03", "seller": dict(SELLER), "buyer": dict(BUYER),
         "payment": {"iban": IBAN}, "delivery": {"date": "2027-01-10"},
         "lines": [{"name": "Teil", "quantity": 2, "unit": "piece", "unit_price": "49.90", "vat_category": "S", "vat_rate": 19},
                   {"name": "Montage", "quantity": "1.5", "unit": "hour", "unit_price": "85.00", "vat_category": "S", "vat_rate": 19}]}
    d.update(kw)
    return d


def build(fmt="xrechnung-ubl", **kw):
    s = spec(**kw)
    s["format"] = fmt
    doc, defaults = create.build(s, None, "en")
    xml = writers.to_ubl(doc) if doc.syntax == "ubl" else writers.to_cii(doc)
    return doc, xml


def check_xml(xml: str):
    doc = parse.parse_root(xmlio.parse_xml_bytes(xml.encode(), 10**7))
    return doc, rules.check(doc)


def rule_ids(findings, severity=None):
    return {f.rule for f in findings if severity is None or f.severity == severity}


class FakeCtx:
    def __init__(self, settings=None):
        self.settings = dict(settings or {})
        self.tools, self.commands, self.cli, self.skills = {}, {}, {}, {}

    def get_config(self, key, default=None):
        return self.settings.get(key, default)

    def register_tool(self, **kw):
        self.tools[kw["name"]] = kw

    def register_command(self, name, handler, description=""):
        self.commands[name] = handler

    def register_cli_command(self, name, help, setup_fn, handler_fn):
        self.cli[name] = (setup_fn, handler_fn)

    def register_skill(self, name, path, description=""):
        self.skills[name] = (path, description)


class Money(unittest.TestCase):
    def test_round_half_up(self):
        self.assertEqual(model.q2(Decimal("2.675")), Decimal("2.68"))
        self.assertEqual(model.q2(Decimal("0.005")), Decimal("0.01"))
        self.assertEqual(model.q2(Decimal("-0.005")), Decimal("-0.01"))

    def test_no_negative_zero(self):
        self.assertEqual(str(model.q2(Decimal("-0.001"))), "0.00")
        self.assertEqual(model.fmt_amount(Decimal("-0.00")), "0.00")
        self.assertEqual(model.fmt_plain(Decimal("-0.0")), "0")
        lines = [{"name": "Credit", "quantity": 1, "unit": "piece", "unit_price": "0.32", "discount_amount": "0.33", "vat_category": "S", "vat_rate": 19}]
        for fmt in ("xrechnung-ubl", "xrechnung-cii", "en16931-ubl", "en16931-cii"):
            doc, xml = build(fmt, lines=lines)
            self.assertEqual(doc.totals.net, Decimal("-0.01"))
            self.assertNotIn("-0.00", xml if isinstance(xml, str) else xml.decode("utf-8"), fmt)

    def test_decimal_parsing_is_strict(self):
        for bad in ("1e3", "1,5", "NaN", "Infinity", "", " ", "1 000", "--1", "1."):
            self.assertIsNone(model.to_decimal(bad), bad)
        self.assertEqual(model.to_decimal("-12.50"), Decimal("-12.50"))

    def test_decimals_counted_as_written(self):
        self.assertEqual(model.decimals_of(Decimal("1.500")), 3)
        self.assertEqual(model.decimals_of(Decimal("10")), 0)

    def test_dates(self):
        self.assertEqual(model.parse_iso_date("20270115"), "2027-01-15")
        self.assertIsNone(model.parse_iso_date("2027-02-30"))
        self.assertIsNone(model.parse_iso_date("15.01.2027"))


class SafeXml(unittest.TestCase):
    def test_doctype_refused(self):
        bomb = '<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "aaaa">]><Invoice>&x;</Invoice>'
        with self.assertRaises(xmlio.EInvoiceError) as cm:
            xmlio.parse_xml_bytes(bomb.encode(), 10**6)
        self.assertEqual(cm.exception.error_type, "unsafe_xml")

    def test_entity_refused_in_utf16(self):
        data = ('<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE a><a/>').encode("utf-16")
        with self.assertRaises(xmlio.EInvoiceError):
            xmlio.parse_xml_bytes(data, 10**6)

    def test_lowercase_doctype_refused(self):
        with self.assertRaises(xmlio.EInvoiceError):
            xmlio.parse_xml_bytes(b"<!doctype x><x/>", 1000)

    def test_size_limit(self):
        with self.assertRaises(xmlio.EInvoiceError) as cm:
            xmlio.parse_xml_bytes(b"<a>" + b"x" * 5000 + b"</a>", 1000)
        self.assertEqual(cm.exception.error_type, "too_large")

    def test_not_wellformed(self):
        with self.assertRaises(xmlio.EInvoiceError) as cm:
            xmlio.parse_xml_bytes(b"<a><b></a>", 1000)
        self.assertEqual(cm.exception.error_type, "xml_syntax")

    def test_unknown_root(self):
        with self.assertRaises(xmlio.EInvoiceError) as cm:
            parse.parse_root(xmlio.parse_xml_bytes(b"<Order xmlns='urn:x'/>", 1000))
        self.assertEqual(cm.exception.error_type, "not_an_invoice")

    def test_zugferd1_is_named_not_misread(self):
        root = xmlio.parse_xml_bytes(b'<rsm:CrossIndustryDocument xmlns:rsm="urn:ferd:CrossIndustryDocument:invoice:1p0"/>', 1000)
        with self.assertRaises(xmlio.EInvoiceError) as cm:
            parse.parse_root(root)
        self.assertEqual(cm.exception.error_type, "legacy_zugferd1")


def make_pdf(xml: bytes, compress=True, extra=b"") -> bytes:
    body = zlib.compress(xml) if compress else xml
    flt = b"/Filter /FlateDecode " if compress else b""
    return (b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n2 0 obj\n<< /Type /EmbeddedFile /Subtype /text#2Fxml " + flt + b"/Length %d >>\nstream\n" % len(body)
            + body + b"\nendstream\nendobj\n" + extra + b"trailer\n<< /Root 1 0 R >>\n%%EOF\n")


class PdfExtraction(unittest.TestCase):
    def setUp(self):
        self.doc, self.xml = build("xrechnung-cii")

    def test_flate_stream(self):
        blob, reason = xmlio.extract_pdf_xml(make_pdf(self.xml.encode()), 10**7)
        self.assertEqual(reason, "")
        self.assertIn(b"CrossIndustryInvoice", blob)

    def test_plain_stream(self):
        blob, _ = xmlio.extract_pdf_xml(make_pdf(self.xml.encode(), compress=False), 10**7)
        self.assertIsNotNone(blob)

    def test_pdf_without_xml(self):
        blob, reason = xmlio.extract_pdf_xml(make_pdf(b"just some text", compress=True), 10**7)
        self.assertIsNone(blob)
        self.assertEqual(reason, "no_xml")

    def test_encrypted(self):
        blob, reason = xmlio.extract_pdf_xml(make_pdf(self.xml.encode(), extra=b"4 0 obj\n<< /Encrypt 5 0 R >>\nendobj\n"), 10**7)
        self.assertEqual(reason, "encrypted")

    def test_not_a_pdf(self):
        self.assertEqual(xmlio.extract_pdf_xml(b"hello", 100)[1], "not_pdf")

    def test_decompression_bomb_is_capped(self):
        bomb = zlib.compress(b"<Invoice>" + b"A" * 30_000_000 + b"</Invoice>")
        blob, reason = xmlio.extract_pdf_xml(make_pdf(b"x", extra=b"3 0 obj\n<< /Filter /FlateDecode >>\nstream\n" + bomb + b"\nendstream\nendobj\n"), 1_000_000)
        self.assertIsNone(blob)

    def test_service_reads_pdf_file(self):
        p = HOME / "x.pdf"
        p.write_bytes(make_pdf(self.xml.encode()))
        r = service.read_result(path=str(p))
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["source"], "pdf")
        self.assertEqual(r["invoice"]["number"], "T-1")

    def test_service_plain_pdf_message(self):
        p = HOME / "plain.pdf"
        p.write_bytes(make_pdf(b"hello"))
        r = service.read_result(path=str(p))
        self.assertFalse(r["ok"])
        self.assertEqual(r["error_type"], "no_embedded_xml")


class CreateAndRead(unittest.TestCase):
    def roundtrip(self, fmt, **kw):
        doc, xml = build(fmt, **kw)
        back, found = check_xml(xml)
        return doc, back, found

    def test_standard_totals_ubl_and_cii(self):
        for fmt in ("xrechnung-ubl", "xrechnung-cii", "en16931-ubl", "en16931-cii"):
            doc, back, found = self.roundtrip(fmt)
            self.assertEqual(doc.totals.net, Decimal("227.30"), fmt)  # 2 x 49.90 + 1.5 x 85.00
            self.assertEqual(doc.totals.vat, Decimal("43.19"), fmt)
            self.assertEqual(doc.totals.gross, Decimal("270.49"), fmt)
            self.assertEqual(back.totals.payable, Decimal("270.49"), fmt)
            self.assertEqual(back.number, "T-1")
            self.assertEqual(len(back.lines), 2)
            self.assertEqual(rule_ids(found, "error"), set(), (fmt, rule_ids(found, "error")))

    def test_direct_debit_and_card(self):
        debit = {"means_code": "59", "iban": "DE02120300000000202051", "mandate_reference": "M-77", "creditor_id": "DE98ZZZ09999999999",
                 "debtor_iban": "DE89 3704 0044 0532 0130 00"}
        card = {"means_code": "54", "card_last_digits": "4111 1111 1111 1234", "card_holder": "Erika Musterfrau"}
        for fmt in ("xrechnung-ubl", "xrechnung-cii", "en16931-ubl", "en16931-cii"):
            _, back, found = self.roundtrip(fmt, payment=debit)
            self.assertEqual(rule_ids(found, "error"), set(), fmt)
            self.assertEqual((back.payments[0].mandate_id, back.creditor_id, back.payments[0].debited_iban), ("M-77", "DE98ZZZ09999999999", "DE89370400440532013000"))
            self.assertEqual(back.payments[0].accounts, [], "the seller account must not be in a direct debit")
            _, back, found = self.roundtrip(fmt, payment=card)
            self.assertEqual(rule_ids(found, "error"), set(), fmt)
            self.assertEqual(back.payments[0].card_id, "1234", "never the whole card number")

    def test_xrechnung_ids(self):
        _, back, _ = self.roundtrip("xrechnung-ubl")
        self.assertTrue(back.is_xrechnung())
        _, back2, _ = self.roundtrip("en16931-cii")
        self.assertFalse(back2.is_xrechnung())
        self.assertEqual(back2.customization, model.EN16931_ID)

    def test_mixed_rates(self):
        lines = [{"name": "Buch", "quantity": 3, "unit": "piece", "unit_price": "24.50", "vat_category": "S", "vat_rate": 7},
                 {"name": "Beratung", "quantity": 4, "unit": "hour", "unit_price": "95.00", "vat_category": "S", "vat_rate": 19}]
        doc, back, found = self.roundtrip("xrechnung-cii", lines=lines)
        self.assertEqual({(v.category, v.rate) for v in doc.vat}, {("S", Decimal(7)), ("S", Decimal(19))})
        self.assertEqual(rule_ids(found, "error"), set())

    def test_line_discount_percent_and_document_allowance(self):
        lines = [{"name": "Regal", "quantity": 4, "unit": "piece", "unit_price": "199.99", "vat_category": "S", "vat_rate": 19, "discount_percent": 10}]
        doc, back, found = self.roundtrip("xrechnung-ubl", lines=lines, allowances=[{"percent": 3, "reason": "Treue", "vat_rate": 19}],
                                          charges=[{"amount": "12.50", "reason": "Versand"}])
        self.assertEqual(doc.lines[0].net, Decimal("719.96"))  # 799.96 - 79.996 rounded
        self.assertEqual(doc.totals.allowances, Decimal("21.60"))
        self.assertEqual(doc.totals.charges, Decimal("12.50"))
        self.assertEqual(rule_ids(found, "error"), set())

    def test_reverse_charge(self):
        buyer = dict(BUYER, vat_id="DE987654321")
        lines = [{"name": "Bauleistung", "quantity": 1, "unit": "lump sum", "unit_price": "5000", "vat_category": "AE"}]
        doc, back, found = self.roundtrip("xrechnung-cii", lines=lines, buyer=buyer)
        self.assertEqual(doc.totals.vat, Decimal("0.00"))
        self.assertEqual(doc.vat[0].category, "AE")
        self.assertTrue(doc.vat[0].reason)
        self.assertEqual(rule_ids(found, "error"), set())

    def test_small_business_needs_no_vat_id(self):
        seller = dict(SELLER)
        seller.pop("vat_id")
        lines = [{"name": "Gartenpflege", "quantity": 6, "unit": "hour", "unit_price": "40", "vat_category": "E"}]
        doc, defaults = create.build(dict(spec(lines=lines, seller=seller, small_business=True), format="xrechnung-ubl"), None, "de")
        self.assertIn("19 UStG", doc.vat[0].reason)
        self.assertEqual(doc.seller.ids, [("12/345/67890", "")])

    def test_category_o_has_no_seller_vat_id_and_a_zero_breakdown_rate(self):
        seller = dict(SELLER)
        seller.pop("vat_id")
        lines = [{"name": "Auslagen", "quantity": 1, "unit": "piece", "unit_price": "80", "vat_category": "O"}]
        doc, back, found = self.roundtrip("xrechnung-ubl", lines=lines, seller=seller)
        self.assertEqual(doc.vat[0].rate, Decimal(0))
        self.assertIsNone(doc.lines[0].vat_rate)
        self.assertEqual(rule_ids(found, "error"), set())

    def test_credit_note_ubl_and_cii(self):
        pre = {"number": "T-0", "date": "2027-01-01"}
        d1, b1, f1 = self.roundtrip("xrechnung-ubl", type="credit_note", preceding_invoice=pre)
        self.assertEqual(d1.kind, "CreditNote")
        self.assertEqual(b1.kind, "CreditNote")
        self.assertEqual(b1.type_code, "381")
        self.assertEqual(rule_ids(f1, "error"), set())
        _, b2, f2 = self.roundtrip("xrechnung-cii", type="credit_note", preceding_invoice=pre)
        self.assertEqual(b2.kind, "CreditNote")
        self.assertEqual(b2.preceding, [("T-0", "2027-01-01")])
        self.assertEqual(rule_ids(f2, "error"), set())

    def test_corrected_invoice_needs_preceding(self):
        with self.assertRaises(xmlio.EInvoiceError) as cm:
            build("xrechnung-ubl", type="corrected")
        self.assertIn("preceding_invoice.number", " ".join(cm.exception.missing))

    def test_skonto_text_is_structured_and_ends_with_line_break(self):
        s = spec()
        s["payment"] = {"iban": IBAN, "skonto": {"days": 14, "percent": 2}}
        s["format"] = "xrechnung-ubl"
        doc, _ = create.build(s, None, "en")
        self.assertEqual(doc.payment_terms, "#SKONTO#TAGE=14#PROZENT=2.00#\n")
        _, found = check_xml(writers.to_ubl(doc))
        self.assertNotIn("BR-DE-18", rule_ids(found))

    def test_period_and_quantity_decimals(self):
        lines = [{"name": "Programmierung", "quantity": "38.5", "unit": "hour", "unit_price": "110", "vat_category": "S", "vat_rate": 19,
                  "period_start": "2027-01-01", "period_end": "2027-01-31"}]
        doc, back, found = self.roundtrip("xrechnung-cii", lines=lines, delivery=None, period={"start": "2027-01-01", "end": "2027-01-31"})
        self.assertEqual(back.lines[0].quantity, Decimal("38.5"))
        self.assertEqual(back.lines[0].period_end, "2027-01-31")
        self.assertEqual(rule_ids(found, "error"), set())

    def test_price_with_four_decimals_is_kept(self):
        lines = [{"name": "Kleinteil", "quantity": 3, "unit": "piece", "unit_price": "0.3333", "vat_category": "S", "vat_rate": 19}]
        doc, xml = build("xrechnung-ubl", lines=lines)
        self.assertIn("0.3333", xml)
        self.assertEqual(doc.lines[0].net, Decimal("1.00"))

    def test_unit_aliases(self):
        self.assertEqual(create._unit("Stunden"), "HUR")
        self.assertEqual(create._unit("piece"), "C62")
        self.assertEqual(create._unit("XYZ"), "XYZ")

    def test_float_numbers_do_not_leak_binary_noise(self):
        lines = [{"name": "A", "quantity": 3, "unit": "piece", "unit_price": 0.1, "vat_category": "S", "vat_rate": 19}]
        doc, _ = build("en16931-ubl", lines=lines)
        self.assertEqual(doc.lines[0].price, Decimal("0.1"))
        self.assertEqual(doc.lines[0].net, Decimal("0.30"))

    def test_en16931_needs_no_xrechnung_extras(self):
        s = spec(buyer_reference="")
        s["format"] = "en16931-ubl"
        s["seller"] = {k: v for k, v in SELLER.items() if k not in ("contact_name", "phone", "email")}
        s["buyer"] = {k: v for k, v in BUYER.items() if k not in ("city", "postcode", "email")}
        doc, _ = create.build(s, None, "en")
        self.assertEqual(doc.customization, model.EN16931_ID)

    def test_seller_default_from_setting(self):
        s = spec()
        s.pop("seller")
        s["format"] = "xrechnung-ubl"
        doc, _ = create.build(s, SELLER, "en")
        self.assertEqual(doc.seller.name, SELLER["name"])


class MissingDataIsAskedNeverInvented(unittest.TestCase):
    def missing(self, **kw):
        s = spec(**kw)
        s["format"] = kw.get("format", "xrechnung-ubl")
        with self.assertRaises(xmlio.EInvoiceError) as cm:
            create.build(s, None, "en")
        self.assertEqual(cm.exception.error_type, "missing_fields")
        return " | ".join(cm.exception.missing)

    def test_no_vat_id_no_tax_number(self):
        seller = {k: v for k, v in SELLER.items() if k not in ("vat_id", "tax_number")}
        m = self.missing(seller=seller)
        self.assertIn("seller.legal_id or seller.id or seller.vat_id", m)

    def test_no_iban(self):
        m = self.missing(payment={})
        self.assertIn("payment.iban", m)

    def test_direct_debit_and_card_ask_for_their_data(self):
        m = self.missing(payment={"means_code": "59", "iban": "DE02120300000000202051"})
        for key in ("payment.mandate_reference", "payment.creditor_id", "payment.debtor_iban"):
            self.assertIn(key, m)
        self.assertIn("payment.card_last_digits", self.missing(payment={"means_code": "54"}))

    def test_no_leitweg(self):
        self.assertIn("buyer_reference", self.missing(buyer_reference=""))

    def test_no_number_and_date(self):
        m = self.missing(number="", issue_date="")
        self.assertIn("number", m)
        self.assertIn("issue_date", m)

    def test_line_without_unit_and_price(self):
        m = self.missing(lines=[{"name": "x", "quantity": 1, "vat_category": "S", "vat_rate": 19}])
        self.assertIn("lines[1].unit", m)
        self.assertIn("lines[1].unit_price", m)

    def test_category_e_without_reason(self):
        m = self.missing(lines=[{"name": "x", "quantity": 1, "unit": "piece", "unit_price": 1, "vat_category": "E"}])
        self.assertIn("vat_exemption_reasons.E", m)

    def test_standard_rate_needs_rate(self):
        m = self.missing(lines=[{"name": "x", "quantity": 1, "unit": "piece", "unit_price": 1, "vat_category": "S"}])
        self.assertIn("vat_rate", m)

    def test_intra_community_needs_date(self):
        buyer = dict(BUYER, country="FR", vat_id="FR12345678901")
        m = self.missing(buyer=buyer, delivery=None, lines=[{"name": "x", "quantity": 1, "unit": "piece", "unit_price": 1, "vat_category": "K"}])
        self.assertIn("delivery.date", m)

    def test_bad_number_text(self):
        with self.assertRaises(xmlio.EInvoiceError) as cm:
            create.build(dict(spec(lines=[{"name": "x", "quantity": "1e3", "unit": "piece", "unit_price": 1, "vat_category": "S", "vat_rate": 19}]), format="xrechnung-ubl"), None, "en")
        self.assertEqual(cm.exception.error_type, "bad_input")

    def test_tool_answer_lists_missing_items(self):
        h = tools.make_handlers(lambda k, d=None: d)["einvoice_create"]
        r = json.loads(h({"invoice": {"number": "1"}}))
        self.assertFalse(r["ok"])
        self.assertEqual(r["error_type"], "missing_fields")
        self.assertTrue(r["missing"])
        self.assertIn("Do not invent", r["next_step"])


class Rules(unittest.TestCase):
    def broken(self, old, new, fmt="xrechnung-ubl", count=1, **kw):
        _, xml = build(fmt, **kw)
        self.assertIn(old, xml, old)
        return check_xml(xml.replace(old, new, count))[1]

    def test_clean_invoice_has_no_errors(self):
        _, xml = build()
        self.assertEqual(rule_ids(check_xml(xml)[1], "error"), set())

    def test_missing_number(self):
        f = self.broken("<cbc:ID>T-1</cbc:ID>", "")
        self.assertIn("BR-02", rule_ids(f, "error"))

    def test_wrong_totals(self):
        f = self.broken('<cbc:TaxInclusiveAmount currencyID="EUR">270.49', '<cbc:TaxInclusiveAmount currencyID="EUR">270.00')
        ids = rule_ids(f, "error")
        self.assertIn("BR-CO-15", ids)
        self.assertIn("BR-CO-16", ids)

    def test_line_sum_wrong(self):
        self.assertIn("BR-CO-10", rule_ids(self.broken('<cbc:LineExtensionAmount currencyID="EUR">227.30', '<cbc:LineExtensionAmount currencyID="EUR">200.00'), "error"))

    def test_vat_amount_wrong(self):
        ids = rule_ids(self.broken('<cbc:TaxAmount currencyID="EUR">43.19</cbc:TaxAmount>\n      <cac:TaxCategory', '<cbc:TaxAmount currencyID="EUR">40.00</cbc:TaxAmount>\n      <cac:TaxCategory'), "error")
        self.assertTrue({"BR-CO-17", "BR-S-09"} & ids, ids)

    def test_three_decimals(self):
        ids = rule_ids(self.broken('<cbc:PayableAmount currencyID="EUR">270.49', '<cbc:PayableAmount currencyID="EUR">270.491'), "error")
        self.assertIn("BR-DEC-18", ids)

    def test_unknown_currency_and_country(self):
        self.assertIn("BR-CL-04", rule_ids(self.broken("<cbc:DocumentCurrencyCode>EUR", "<cbc:DocumentCurrencyCode>XYZ"), "error"))
        self.assertIn("BR-CL-14", rule_ids(self.broken("<cbc:IdentificationCode>DE", "<cbc:IdentificationCode>ZZ"), "error"))

    def test_xrechnung_only_rules(self):
        f_x = self.broken("<cbc:BuyerReference>04011000-12345-03</cbc:BuyerReference>", "")
        self.assertIn("BR-DE-15", rule_ids(f_x, "error"))
        f_e = self.broken("<cbc:BuyerReference>04011000-12345-03</cbc:BuyerReference>", "", fmt="en16931-ubl")
        self.assertNotIn("BR-DE-15", rule_ids(f_e))

    def test_missing_contact_phone(self):
        self.assertIn("BR-DE-6", rule_ids(self.broken("<cbc:Telephone>+49 30 1234567</cbc:Telephone>", ""), "error"))

    def test_iban_checksum_is_only_a_warning(self):
        f = self.broken(IBAN, "DE02120300000000202052")
        self.assertIn("BR-DE-19", rule_ids(f, "warning"))
        self.assertIn("PL-IBAN", rule_ids(f, "warning"))
        self.assertEqual(rule_ids(f, "error"), set())

    def test_type_code_outside_xrechnung_list_is_a_warning(self):
        f = self.broken("<cbc:InvoiceTypeCode>380", "<cbc:InvoiceTypeCode>751")
        self.assertIn("BR-DE-17", rule_ids(f, "warning"))
        self.assertEqual(rule_ids(f, "error"), set())

    def test_due_date_before_issue(self):
        self.assertIn("PL-DUE", rule_ids(self.broken("<cbc:DueDate>2027-02-14", "<cbc:DueDate>2026-12-01")))

    def test_cii_without_lines_profile_note(self):
        _, xml = build("en16931-cii")
        xml = xml.replace("urn:cen.eu:en16931:2017<", "urn:factur-x.eu:1p0:minimum<")
        doc, found = check_xml(re.sub(r"<ram:IncludedSupplyChainTradeLineItem>.*?</ram:IncludedSupplyChainTradeLineItem>\n", "", xml, flags=re.S))
        self.assertEqual(doc.cii_profile, "MINIMUM")
        self.assertIn("PL-PROFILE", rule_ids(found, "info"))
        self.assertNotIn("BR-16", rule_ids(found))

    def test_extension_totals_are_notes_not_errors(self):
        f = self.broken("urn:xeinkauf.de:kosit:xrechnung_3.0<", "urn:xeinkauf.de:kosit:xrechnung_3.0#conformant#urn:xeinkauf.de:kosit:extension:xrechnung_3.0<")
        self.assertEqual(rule_ids(f, "error"), set())
        f2 = self.broken("urn:xeinkauf.de:kosit:xrechnung_3.0<", "urn:xeinkauf.de:kosit:xrechnung_3.0#conformant#urn:xeinkauf.de:kosit:extension:xrechnung_3.0<")
        self.assertIsNotNone(f2)

    def test_reverse_charge_without_buyer_vat(self):
        lines = [{"name": "Bau", "quantity": 1, "unit": "lump sum", "unit_price": "100", "vat_category": "AE"}]
        _, xml = build("en16931-ubl", lines=lines, buyer=dict(BUYER, vat_id="DE987654321"))
        broken = xml.replace("<cbc:CompanyID>DE987654321</cbc:CompanyID>", "<cbc:CompanyID></cbc:CompanyID>")
        self.assertIn("BR-AE-02", rule_ids(check_xml(broken)[1], "error"))

    def test_rate_must_fit_category(self):
        lines = [{"name": "Bau", "quantity": 1, "unit": "lump sum", "unit_price": "100", "vat_category": "AE"}]
        _, xml = build("en16931-ubl", lines=lines, buyer=dict(BUYER, vat_id="DE987654321"))
        broken = xml.replace("<cbc:Percent>0.00</cbc:Percent>\n        <cac:TaxScheme>", "<cbc:Percent>19.00</cbc:Percent>\n        <cac:TaxScheme>", 1)
        self.assertIn("BR-AE-05", rule_ids(check_xml(broken)[1], "error"))

    def test_messages_in_both_languages(self):
        f = [x for x in rules.check(parse.parse_root(xmlio.parse_xml_bytes(build("xrechnung-ubl")[1].replace("<cbc:ID>T-1</cbc:ID>", "").encode(), 10**7))) if x.rule == "BR-02"][0]
        self.assertIn("missing", f.as_dict("en")["message"])
        self.assertIn("fehlt", f.as_dict("de")["message"])
        self.assertTrue(f.as_dict("en")["fix"])

    def test_every_rule_message_renders(self):
        for rule in messages.MSG:
            for lang in ("en", "de"):
                text = messages.render(rule, lang, "BT-1", line="1", value="x", have="1", want="2", cat="S", rate="19", detail="d")
                self.assertTrue(text, (rule, lang))

    def test_no_dashes_in_texts(self):
        blob = json.dumps([messages.MSG, messages.BT, schemas.ALL_SCHEMAS], ensure_ascii=False)
        self.assertNotRegex(blob, "[\u2013\u2014]")

    def test_iban_and_vat_helpers(self):
        self.assertTrue(codes.iban_ok(IBAN))
        self.assertTrue(codes.iban_ok("DE02 1203 0000 0000 2020 51"))
        self.assertFalse(codes.iban_ok("DE02120300000000202052"))
        self.assertFalse(codes.iban_ok("XX"))
        self.assertTrue(codes.vat_id_shape_ok("DE123456789"))
        self.assertFalse(codes.vat_id_shape_ok("DE12345"))
        self.assertTrue(codes.vat_id_shape_ok("ZZ123"))  # unknown prefix: no opinion


class Speed(unittest.TestCase):
    def timed(self, fn):
        t = time.time()
        fn()
        self.assertLess(time.time() - t, 2.0)

    def test_large_invoice(self):
        lines = [{"name": "Posten %d" % i, "quantity": 1, "unit": "piece", "unit_price": "1.00", "vat_category": "S", "vat_rate": 19} for i in range(1500)]
        _, xml = build("xrechnung-cii", lines=lines)
        self.timed(lambda: check_xml(xml))

    def test_adversarial_text_fields(self):
        base = build("xrechnung-ubl")[1]
        for run in ("\n" * 200_000, " " * 200_000, "\t" * 200_000, "#" * 200_000, "\n \n " * 60_000, "](" * 60_000, "<a@" * 60_000, "a@" + "b" * 200_000):
            x = base.replace("<cac:PaymentTerms>", "<cac:PaymentTerms><cbc:Note>%s</cbc:Note></cac:PaymentTerms><cac:PaymentTerms>" % run.replace("<", "&lt;")) if "<cac:PaymentTerms>" in base \
                else base.replace("<cac:TaxTotal>", "<cac:PaymentTerms><cbc:Note>%s</cbc:Note></cac:PaymentTerms><cac:TaxTotal>" % run.replace("<", "&lt;"), 1)
            self.timed(lambda: check_xml(x))
        d = parse.parse_root(xmlio.parse_xml_bytes(base.encode(), 10**7))
        for run in ("\n" * 200_000, "\n \n " * 60_000, "#" * 200_000, "a@" + "b" * 200_000):
            d.payment_terms = run
            d.seller.contact.email = run
            self.timed(lambda: rules.check(d))


class ToolsAndView(unittest.TestCase):
    def setUp(self):
        self.h = tools.make_handlers(lambda k, d=None: {"output_dir": str(HOME / "out")}.get(k, d))
        self.xml_path = HOME / "inv.xml"
        self.xml_path.write_text(build("xrechnung-ubl")[1], encoding="utf-8")

    def call(self, name, args):
        out = self.h[name](args)
        self.assertIsInstance(out, str)
        return json.loads(out)

    def test_read(self):
        r = self.call("einvoice_read", {"path": str(self.xml_path)})
        self.assertTrue(r["ok"])
        self.assertEqual(r["format"], "XRechnung 3.0 (UBL)")
        self.assertIn("T-1", r["summary"])
        self.assertEqual(r["invoice"]["totals"]["payable"], "270.49")
        self.assertNotIn("issues", r["invoice"])

    def test_check_inline_xml(self):
        r = self.call("einvoice_check", {"xml": self.xml_path.read_text()})
        self.assertTrue(r["ok"] and r["valid"], r)
        self.assertIn("not the official validator", r["coverage"].lower())

    def test_check_reports_findings_with_fix(self):
        bad = self.xml_path.read_text().replace("<cbc:ID>T-1</cbc:ID>", "")
        r = self.call("einvoice_check", {"xml": bad})
        self.assertFalse(r["valid"])
        f = [x for x in r["findings"] if x["rule"] == "BR-02"][0]
        self.assertEqual(f["field"], "BT-1")
        self.assertTrue(f["fix"])

    def test_german_text_for_german_invoice(self):
        bad = self.xml_path.read_text().replace("<cbc:ID>T-1</cbc:ID>", "")
        r = self.call("einvoice_check", {"xml": bad})
        self.assertIn("fehlt", r["findings"][0]["message"])

    def test_errors_are_json_never_exceptions(self):
        for name in self.h:
            for args in (None, {}, {"path": 5}, {"path": "/nonexistent/x.xml"}, {"xml": "<<<"}, {"invoice": 5}, {"path": str(HOME)}, "text", [], {"path": "x.txt"}):
                out = self.h[name](args)
                data = json.loads(out)
                self.assertIn("ok", data)
                if not data["ok"]:
                    self.assertIn("error_type", data)

    def test_extension_and_file_checks(self):
        (HOME / "a.txt").write_text("x")
        self.assertEqual(self.call("einvoice_read", {"path": str(HOME / "a.txt")})["error_type"], "bad_extension")
        self.assertEqual(self.call("einvoice_read", {"path": str(HOME / "none.xml")})["error_type"], "file_not_found")
        self.assertEqual(self.call("einvoice_read", {})["error_type"], "missing_input")

    def test_max_file_setting(self):
        h = tools.make_handlers(lambda k, d=None: {"max_file_mb": 1}.get(k, d))
        big = HOME / "big.xml"
        big.write_text("<Invoice>" + "x" * (2 * 1024 * 1024) + "</Invoice>")
        self.assertEqual(json.loads(h["einvoice_read"]({"path": str(big)}))["error_type"], "too_large")

    def test_doctype_file_refused_by_tool(self):
        p = HOME / "evil.xml"
        p.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a SYSTEM "file:///etc/passwd">]><Invoice>&a;</Invoice>')
        r = self.call("einvoice_read", {"path": str(p)})
        self.assertEqual(r["error_type"], "unsafe_xml")

    def test_view_writes_one_safe_html_file(self):
        r = self.call("einvoice_view", {"path": str(self.xml_path)})
        self.assertTrue(r["ok"], r)
        html = Path(r["html_path"]).read_text(encoding="utf-8")
        self.assertNotIn("<script", html.lower())
        self.assertNotRegex(html, r"(?i)(src|href)=[\"']?https?://")
        self.assertIn("270,49 EUR", html)                       # a German invoice reads German
        self.assertIn("DE02 1203 0000", html)
        r2 = self.call("einvoice_view", {"path": str(self.xml_path)})
        self.assertNotEqual(r["html_path"], r2["html_path"])  # never overwrites

    def test_view_speaks_plainly(self):
        lines = [{"name": "Work", "quantity": "1234.5", "unit": "hour", "unit_price": "0.3333", "vat_category": "S", "vat_rate": 19, "discount_amount": "0.00"}]
        doc, _ = build("xrechnung-ubl", lines=lines, payment={"iban": "DE02120300000000202051", "skonto": {"days": 14, "percent": 2}}, note="#AAC#Thank you")
        doc.payee.present, doc.payee.name = True, "Factoring <Bank>"
        en, de = (view.render_html(doc, [], lang, "x") for lang in ("en", "de"))
        for part in ("1,234.5 h", "0.3333", "2 % cash discount when paid within 14 days", "SEPA bank transfer", "Paid to", "Factoring &lt;Bank&gt;", "Thank you", "15 Jan 2027"):
            self.assertIn(part, en)
        for part in ("1.234,5 Std.", "0,3333", "2 % Skonto bei Zahlung innerhalb von 14 Tagen", "SEPA-\u00dcberweisung", "Zahlungsempf\u00e4nger", "15.01.2027"):
            self.assertIn(part, de)
        for page in (en, de):
            for raw in ("#SKONTO#", "#AAC#", "HUR", "\u22120", "None"):
                self.assertNotIn(raw, page)
        self.assertEqual({len(v) for table in (view.T, view.KINDS, view.UNITS, view.MEANS, view.CATS) for v in table.values()}, {2})

    def test_view_escapes_markup_from_the_invoice(self):
        evil = self.xml_path.read_text().replace("Probe Werkstatt GmbH", "&lt;script&gt;alert(1)&lt;/script&gt;")
        r = self.call("einvoice_view", {"xml": evil})
        html = Path(r["html_path"]).read_text(encoding="utf-8")
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;", html)

    def test_create_writes_checked_file_and_never_overwrites(self):
        s = spec()
        s["format"] = "xrechnung-cii"
        a = self.call("einvoice_create", {"invoice": s})
        b = self.call("einvoice_create", {"invoice": s})
        self.assertTrue(a["ok"] and b["ok"], a)
        self.assertNotEqual(a["path"], b["path"])
        self.assertEqual(a["totals"]["payable"], "270.49")
        r = self.call("einvoice_check", {"path": a["path"]})
        self.assertTrue(r["valid"])

    def test_create_accepts_json_text(self):
        s = spec()
        r = self.call("einvoice_create", {"invoice": json.dumps(s)})
        self.assertTrue(r["ok"], r)

    def test_create_refuses_when_self_check_fails(self):
        before = set((HOME / "out").glob("*.xml")) if (HOME / "out").exists() else set()
        s = spec()
        s["buyer"] = dict(BUYER, country="ZZ")
        r = self.call("einvoice_create", {"invoice": s})
        self.assertFalse(r["ok"])
        self.assertEqual(r["error_type"], "self_check_failed")
        after = set((HOME / "out").glob("*.xml")) if (HOME / "out").exists() else set()
        self.assertEqual(before, after)

    def test_seller_setting_is_used(self):
        h = tools.make_handlers(lambda k, d=None: {"seller": SELLER, "output_dir": str(HOME / "out2")}.get(k, d))
        s = spec()
        s.pop("seller")
        r = json.loads(h["einvoice_create"]({"invoice": s}))
        self.assertTrue(r["ok"], r)


class Registration(unittest.TestCase):
    def test_register(self):
        ctx = FakeCtx()
        plugin.register(ctx)
        self.assertEqual(set(ctx.tools), {"einvoice_read", "einvoice_check", "einvoice_create", "einvoice_view"})
        self.assertIn("e-invoice", ctx.commands)
        self.assertIn("e-invoice", ctx.cli)
        path, desc = ctx.skills["handle-invoice"]
        self.assertTrue(Path(path).is_file())
        self.assertLessEqual(len(desc), 200)

    def test_manifest_matches_registrations(self):
        text = (ROOT / "plugin.yaml").read_text()
        declared = set(re.findall(r"^  - (einvoice_\w+)$", text, re.M))
        self.assertEqual(declared, {s["name"] for s in schemas.ALL_SCHEMAS})
        self.assertIn("provides_hooks: []", text)

    def test_first_sentence_fits_tool_search(self):
        for s in schemas.ALL_SCHEMAS:
            first = s["description"].split(". ")[0]
            self.assertLessEqual(len(first), 60, first)
            self.assertNotIn("Art.", first)

    def test_slash_command(self):
        ctx = FakeCtx()
        plugin.register(ctx)
        p = HOME / "slash.xml"
        p.write_text(build("xrechnung-ubl")[1], encoding="utf-8")
        out = ctx.commands["e-invoice"](str(p))
        self.assertIn("T-1", out)
        self.assertIn("In Ordnung, keine Fehler gefunden (0 Warnungen, 0 Hinweise)", out)        # a German invoice, so German words
        self.assertIn("Usage", ctx.commands["e-invoice"](""))
        self.assertIn("Error", ctx.commands["e-invoice"]("/nonexistent.xml"))

    def test_cli_handlers(self):
        import argparse
        ctx = FakeCtx()
        plugin.register(ctx)
        setup, handler = ctx.cli["e-invoice"]
        parser = argparse.ArgumentParser()
        setup(parser)
        p = HOME / "cli.xml"
        p.write_text(build("xrechnung-ubl")[1], encoding="utf-8")
        import io
        from contextlib import redirect_stdout
        for cmd in ("read", "check", "view"):
            args = parser.parse_args([cmd, str(p)])
            buf = io.StringIO()
            with redirect_stdout(buf):
                handler(args)
            self.assertTrue(buf.getvalue().strip(), cmd)
        spec_file = HOME / "spec.json"
        spec_file.write_text(json.dumps(spec()))
        buf = io.StringIO()
        with redirect_stdout(buf):
            handler(parser.parse_args(["create", str(spec_file), "--json"]))
        self.assertTrue(json.loads(buf.getvalue())["ok"])

    def test_the_printed_words_follow_the_language(self):
        """Up to the first live test on Hermes 1.1.2 the head was always English, above findings in German."""
        broken = build("xrechnung-ubl")[1].replace(">227.30</cbc:TaxExclusiveAmount>", ">1.00</cbc:TaxExclusiveAmount>")
        for language, head, word, other in (("de", "Fehler gefunden: ", "  Fehler  BR-CO-13", "error"), ("en", "Errors found: ", "  error   BR-CO-13", "Fehler")):
            out = plugin._human(service.check_result(xml=broken, language=language))
            self.assertIn(head, out)
            self.assertIn(word, out)
            self.assertNotIn(other, out)
        one = {"ok": True, "valid": True, "counts": {"errors": 0, "warnings": 1, "infos": 2}, "findings": []}
        self.assertIn("OK, no errors found (1 warning, 2 notes)", plugin._human(one))
        self.assertIn("(1 Warnung, 2 Hinweise)", plugin._human({**one, "language": "de"}))
        made = service.create_result(spec(), out_dir=str(HOME / "words"), language="de")
        self.assertRegex(plugin._human(made), r"^Erstellt: \S+\.xml\nNetto 227\.30, USt 43\.19, brutto 270\.49 EUR\. Zahlbetrag 270\.49 EUR\.$")

    def test_no_private_hermes_imports(self):
        for f in ROOT.glob("*.py"):
            self.assertNotRegex(f.read_text(), r"(?m)^\s*(from|import)\s+(agent|hermes_cli|hermes_sdk|tools)\b", f.name)


if __name__ == "__main__":
    unittest.main()
