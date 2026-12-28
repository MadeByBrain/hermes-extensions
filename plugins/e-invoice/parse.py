"""Readers: UBL 2.1 (Invoice, CreditNote) and UN/CEFACT CII D16B to the common model."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Optional

from .model import (
    Address, AllowanceCharge, Attachment, Contact, Delivery, Invoice, Line, Party, PayAccount, Payment,
    VatBreak, parse_iso_date, to_decimal,
)
from .xmlio import EInvoiceError, local

NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
    "qdt": "urn:un:unece:uncefact:data:standard:QualifiedDataType:100",
}
UBL_INVOICE = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
UBL_CREDIT = "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"


class _Reader:
    """Small helper around one element with namespace-aware text access."""

    def __init__(self, doc: Invoice):
        self.doc = doc

    def text(self, el: Optional[ET.Element], path: str) -> str:
        if el is None:
            return ""
        node = el.find(path, NS)
        if node is None or node.text is None:
            return ""
        return node.text.strip()

    def raw(self, el: Optional[ET.Element], path: str) -> str:
        """Text as written (line breaks kept), only used where they matter (payment terms)."""
        if el is None:
            return ""
        node = el.find(path, NS)
        return node.text if node is not None and node.text else ""

    def attr(self, el: Optional[ET.Element], path: str, name: str) -> str:
        if el is None:
            return ""
        node = el.find(path, NS) if path else el
        return (node.get(name) or "").strip() if node is not None else ""

    def num(self, el: Optional[ET.Element], path: str, label: str):
        t = self.text(el, path)
        if t == "":
            return None
        v = to_decimal(t)
        if v is None:
            self.doc.issues.append(("bad_number", "%s: '%s' is not a valid decimal number" % (label, t[:40])))
        return v

    def date(self, el: Optional[ET.Element], path: str, label: str) -> str:
        t = self.text(el, path)
        if t == "":
            return ""
        d = parse_iso_date(t)
        if d is None:
            self.doc.issues.append(("bad_date", "%s: '%s' is not a valid date" % (label, t[:40])))
            return t
        return d


# ============================================================================== UBL


def _ubl_address(r: _Reader, el: Optional[ET.Element]) -> Address:
    if el is None:
        return Address()
    lines = [r.text(a, "cbc:Line") for a in el.findall("cac:AddressLine", NS)]
    return Address(
        street=r.text(el, "cbc:StreetName"), street2=r.text(el, "cbc:AdditionalStreetName"),
        street3=lines[0] if lines else "", city=r.text(el, "cbc:CityName"), postcode=r.text(el, "cbc:PostalZone"),
        subdivision=r.text(el, "cbc:CountrySubentity"), country=r.text(el, "cac:Country/cbc:IdentificationCode"))


def _ubl_party(r: _Reader, el: Optional[ET.Element]) -> Party:
    p = Party()
    if el is None:
        return p
    p.present = True
    p.endpoint = r.text(el, "cbc:EndpointID")
    p.endpoint_scheme = r.attr(el, "cbc:EndpointID", "schemeID")
    for pid in el.findall("cac:PartyIdentification/cbc:ID", NS):
        p.ids.append(((pid.text or "").strip(), (pid.get("schemeID") or "").strip()))
    p.trading_name = r.text(el, "cac:PartyName/cbc:Name")
    p.name = r.text(el, "cac:PartyLegalEntity/cbc:RegistrationName")
    p.legal_id = r.text(el, "cac:PartyLegalEntity/cbc:CompanyID")
    p.legal_id_scheme = r.attr(el, "cac:PartyLegalEntity/cbc:CompanyID", "schemeID")
    p.legal_info = r.text(el, "cac:PartyLegalEntity/cbc:CompanyLegalForm")
    for pts in el.findall("cac:PartyTaxScheme", NS):
        cid = r.text(pts, "cbc:CompanyID")
        scheme = r.text(pts, "cac:TaxScheme/cbc:ID").upper()
        if scheme == "VAT":
            p.vat_id = cid
        else:
            p.tax_id = cid
    p.address = _ubl_address(r, el.find("cac:PostalAddress", NS))
    c = el.find("cac:Contact", NS)
    if c is not None:
        p.contact = Contact(name=r.text(c, "cbc:Name"), phone=r.text(c, "cbc:Telephone"), email=r.text(c, "cbc:ElectronicMail"))
    return p


def _ubl_ac(r: _Reader, el: ET.Element, label: str) -> AllowanceCharge:
    return AllowanceCharge(
        is_charge=r.text(el, "cbc:ChargeIndicator").lower() == "true",
        amount=r.num(el, "cbc:Amount", label + " amount"), base=r.num(el, "cbc:BaseAmount", label + " base"),
        percent=r.num(el, "cbc:MultiplierFactorNumeric", label + " percent"),
        reason=r.text(el, "cbc:AllowanceChargeReason"), reason_code=r.text(el, "cbc:AllowanceChargeReasonCode"),
        vat_cat=r.text(el, "cac:TaxCategory/cbc:ID"), vat_rate=r.num(el, "cac:TaxCategory/cbc:Percent", label + " VAT rate"))


def _parse_ubl(root: ET.Element, doc: Invoice) -> None:
    r = _Reader(doc)
    doc.syntax = "ubl"
    doc.kind = local(root.tag)
    credit = doc.kind == "CreditNote"
    doc.customization = r.text(root, "cbc:CustomizationID")
    doc.profile_id = r.text(root, "cbc:ProfileID")
    doc.number = r.text(root, "cbc:ID")
    doc.issue_date = r.date(root, "cbc:IssueDate", "BT-2")
    doc.due_date = r.date(root, "cbc:DueDate", "BT-9") or r.date(root, "cac:PaymentMeans/cbc:PaymentDueDate", "BT-9")
    doc.type_code = r.text(root, "cbc:CreditNoteTypeCode" if credit else "cbc:InvoiceTypeCode")
    doc.notes = [(n.text or "").strip() for n in root.findall("cbc:Note", NS)]
    doc.tax_point_date = r.date(root, "cbc:TaxPointDate", "BT-7")
    doc.currency = r.text(root, "cbc:DocumentCurrencyCode")
    doc.tax_currency = r.text(root, "cbc:TaxCurrencyCode")
    doc.buyer_accounting_ref = r.text(root, "cbc:AccountingCost")
    doc.buyer_reference = r.text(root, "cbc:BuyerReference")
    doc.period_start = r.date(root, "cac:InvoicePeriod/cbc:StartDate", "BT-73")
    doc.period_end = r.date(root, "cac:InvoicePeriod/cbc:EndDate", "BT-74")
    doc.tax_point_code = r.text(root, "cac:InvoicePeriod/cbc:DescriptionCode")
    doc.order_ref = r.text(root, "cac:OrderReference/cbc:ID")
    doc.sales_order_ref = r.text(root, "cac:OrderReference/cbc:SalesOrderID")
    for b in root.findall("cac:BillingReference/cac:InvoiceDocumentReference", NS):
        doc.preceding.append((r.text(b, "cbc:ID"), r.date(b, "cbc:IssueDate", "BT-26")))
    doc.despatch_ref = r.text(root, "cac:DespatchDocumentReference/cbc:ID")
    doc.receiving_ref = r.text(root, "cac:ReceiptDocumentReference/cbc:ID")
    doc.tender_ref = r.text(root, "cac:OriginatorDocumentReference/cbc:ID")
    doc.contract_ref = r.text(root, "cac:ContractDocumentReference/cbc:ID")
    doc.project_ref = r.text(root, "cac:ProjectReference/cbc:ID")
    for a in root.findall("cac:AdditionalDocumentReference", NS):
        code = r.text(a, "cbc:DocumentTypeCode")
        if code == "130":
            doc.invoiced_object = r.text(a, "cbc:ID")
            continue
        emb = a.find("cac:Attachment/cbc:EmbeddedDocumentBinaryObject", NS)
        doc.attachments.append(Attachment(
            ref_id=r.text(a, "cbc:ID"), description=r.text(a, "cbc:DocumentDescription"),
            uri=r.text(a, "cac:Attachment/cac:ExternalReference/cbc:URI"),
            mime=(emb.get("mimeCode") or "") if emb is not None else "", filename=(emb.get("filename") or "") if emb is not None else "",
            has_data=emb is not None and bool((emb.text or "").strip()), type_code=code))
    doc.seller = _ubl_party(r, root.find("cac:AccountingSupplierParty/cac:Party", NS))
    doc.buyer = _ubl_party(r, root.find("cac:AccountingCustomerParty/cac:Party", NS))
    # creditor identifier (BT-90): PartyIdentification with schemeID SEPA on seller or payee
    payee_el = root.find("cac:PayeeParty", NS)
    doc.payee = _ubl_party(r, payee_el)
    if doc.payee.present:  # BT-59 is the party name, not the legal registration name
        doc.payee.name = doc.payee.trading_name or doc.payee.name
    for party in (doc.seller, doc.payee):
        keep = []
        for pid, scheme in party.ids:
            if scheme.upper() == "SEPA":
                doc.creditor_id = pid
            else:
                keep.append((pid, scheme))
        party.ids = keep
    tr = root.find("cac:TaxRepresentativeParty", NS)
    doc.tax_rep = _ubl_party(r, tr)
    if doc.tax_rep.present:
        doc.tax_rep.name = doc.tax_rep.trading_name or doc.tax_rep.name
    d = root.find("cac:Delivery", NS)
    if d is not None:
        doc.delivery = Delivery(
            present=True, name=r.text(d, "cac:DeliveryParty/cac:PartyName/cbc:Name"), location_id=r.text(d, "cac:DeliveryLocation/cbc:ID"),
            location_scheme=r.attr(d, "cac:DeliveryLocation/cbc:ID", "schemeID"), date=r.date(d, "cbc:ActualDeliveryDate", "BT-72"),
            address=_ubl_address(r, d.find("cac:DeliveryLocation/cac:Address", NS)))
    for pm in root.findall("cac:PaymentMeans", NS):
        pay = Payment(
            means_code=r.text(pm, "cbc:PaymentMeansCode"), means_text=r.attr(pm, "cbc:PaymentMeansCode", "name"),
            remittance=r.text(pm, "cbc:PaymentID"), card_id=r.text(pm, "cac:CardAccount/cbc:PrimaryAccountNumberID"),
            card_holder=r.text(pm, "cac:CardAccount/cbc:HolderName"), mandate_id=r.text(pm, "cac:PaymentMandate/cbc:ID"),
            debited_iban=r.text(pm, "cac:PaymentMandate/cac:PayerFinancialAccount/cbc:ID"))
        for fa in pm.findall("cac:PayeeFinancialAccount", NS):
            pay.accounts.append(PayAccount(iban=r.text(fa, "cbc:ID"), name=r.text(fa, "cbc:Name"),
                                           bic=r.text(fa, "cac:FinancialInstitutionBranch/cbc:ID")))
        doc.payments.append(pay)
    doc.payment_terms = r.raw(root, "cac:PaymentTerms/cbc:Note")
    for ac in root.findall("cac:AllowanceCharge", NS):
        x = _ubl_ac(r, ac, "document allowance/charge")
        (doc.charges if x.is_charge else doc.allowances).append(x)
    tcur = doc.tax_currency
    for tt in root.findall("cac:TaxTotal", NS):
        amt_el = tt.find("cbc:TaxAmount", NS)
        cur = (amt_el.get("currencyID") or "") if amt_el is not None else ""
        amt = r.num(tt, "cbc:TaxAmount", "BT-110")
        if tcur and cur == tcur and cur != doc.currency:
            doc.totals.vat_acc = amt
            continue
        doc.totals.vat = amt if doc.totals.vat is None else doc.totals.vat
        for st in tt.findall("cac:TaxSubtotal", NS):
            doc.vat.append(VatBreak(
                category=r.text(st, "cac:TaxCategory/cbc:ID"), rate=r.num(st, "cac:TaxCategory/cbc:Percent", "BT-119"),
                taxable=r.num(st, "cbc:TaxableAmount", "BT-116"), tax=r.num(st, "cbc:TaxAmount", "BT-117"),
                reason=r.text(st, "cac:TaxCategory/cbc:TaxExemptionReason"), reason_code=r.text(st, "cac:TaxCategory/cbc:TaxExemptionReasonCode")))
    t = root.find("cac:LegalMonetaryTotal", NS)
    if t is not None:
        T = doc.totals
        T.lines = r.num(t, "cbc:LineExtensionAmount", "BT-106")
        T.net = r.num(t, "cbc:TaxExclusiveAmount", "BT-109")
        T.gross = r.num(t, "cbc:TaxInclusiveAmount", "BT-112")
        T.allowances = r.num(t, "cbc:AllowanceTotalAmount", "BT-107")
        T.charges = r.num(t, "cbc:ChargeTotalAmount", "BT-108")
        T.prepaid = r.num(t, "cbc:PrepaidAmount", "BT-113")
        T.rounding = r.num(t, "cbc:PayableRoundingAmount", "BT-114")
        T.payable = r.num(t, "cbc:PayableAmount", "BT-115")
    for le in root.findall("cac:CreditNoteLine" if credit else "cac:InvoiceLine", NS):
        qpath = "cbc:CreditedQuantity" if credit else "cbc:InvoicedQuantity"
        ln = Line(id=r.text(le, "cbc:ID"), note=r.text(le, "cbc:Note"), quantity=r.num(le, qpath, "BT-129"), unit=r.attr(le, qpath, "unitCode"),
                  net=r.num(le, "cbc:LineExtensionAmount", "BT-131"), accounting_ref=r.text(le, "cbc:AccountingCost"),
                  period_start=r.date(le, "cac:InvoicePeriod/cbc:StartDate", "BT-134"), period_end=r.date(le, "cac:InvoicePeriod/cbc:EndDate", "BT-135"),
                  order_line_ref=r.text(le, "cac:OrderLineReference/cbc:LineID"))
        for dr in le.findall("cac:DocumentReference", NS):
            if r.text(dr, "cbc:DocumentTypeCode") == "130":
                ln.object_id = r.text(dr, "cbc:ID")
                ln.object_scheme = r.attr(dr, "cbc:ID", "schemeID")
        for ac in le.findall("cac:AllowanceCharge", NS):
            x = _ubl_ac(r, ac, "line allowance/charge")
            (ln.charges if x.is_charge else ln.allowances).append(x)
        item = le.find("cac:Item", NS)
        ln.name = r.text(item, "cbc:Name")
        ln.description = r.text(item, "cbc:Description")
        ln.seller_item_id = r.text(item, "cac:SellersItemIdentification/cbc:ID")
        ln.buyer_item_id = r.text(item, "cac:BuyersItemIdentification/cbc:ID")
        ln.std_id = r.text(item, "cac:StandardItemIdentification/cbc:ID")
        ln.std_scheme = r.attr(item, "cac:StandardItemIdentification/cbc:ID", "schemeID")
        ln.class_code = r.text(item, "cac:CommodityClassification/cbc:ItemClassificationCode")
        ln.class_scheme = r.attr(item, "cac:CommodityClassification/cbc:ItemClassificationCode", "listID")
        ln.origin_country = r.text(item, "cac:OriginCountry/cbc:IdentificationCode")
        ln.vat_cat = r.text(item, "cac:ClassifiedTaxCategory/cbc:ID")
        ln.vat_rate = r.num(item, "cac:ClassifiedTaxCategory/cbc:Percent", "BT-152")
        if item is not None:
            for ap in item.findall("cac:AdditionalItemProperty", NS):
                ln.attributes.append((r.text(ap, "cbc:Name"), r.text(ap, "cbc:Value")))
        price = le.find("cac:Price", NS)
        ln.price = r.num(price, "cbc:PriceAmount", "BT-146")
        ln.price_base_qty = r.num(price, "cbc:BaseQuantity", "BT-149")
        ln.price_base_unit = r.attr(price, "cbc:BaseQuantity", "unitCode")
        if price is not None:
            pac = price.find("cac:AllowanceCharge", NS)
            if pac is not None:
                ln.price_discount = r.num(pac, "cbc:Amount", "BT-147")
                ln.price_gross = r.num(pac, "cbc:BaseAmount", "BT-148")
        doc.lines.append(ln)


# ============================================================================== CII


def _cii_date(r: _Reader, el: Optional[ET.Element], path: str, label: str) -> str:
    """CII dates sit in udt:DateTimeString with format 102 (YYYYMMDD)."""
    if el is None:
        return ""
    node = el.find(path + "/udt:DateTimeString", NS)
    if node is None:
        node = el.find(path + "/qdt:DateTimeString", NS)
    if node is None or not (node.text or "").strip():
        return ""
    t = node.text.strip()
    d = parse_iso_date(t)
    if d is None or (node.get("format") not in (None, "102") and len(t) != 10):
        r.doc.issues.append(("bad_date", "%s: '%s' is not a valid date" % (label, t[:40])))
        return d or t
    return d


def _cii_address(r: _Reader, el: Optional[ET.Element]) -> Address:
    if el is None:
        return Address()
    return Address(street=r.text(el, "ram:LineOne"), street2=r.text(el, "ram:LineTwo"), street3=r.text(el, "ram:LineThree"),
                   city=r.text(el, "ram:CityName"), postcode=r.text(el, "ram:PostcodeCode"),
                   subdivision=r.text(el, "ram:CountrySubDivisionName"), country=r.text(el, "ram:CountryID"))


def _cii_party(r: _Reader, el: Optional[ET.Element]) -> Party:
    p = Party()
    if el is None:
        return p
    p.present = True
    p.name = r.text(el, "ram:Name")
    for i in el.findall("ram:ID", NS):
        p.ids.append(((i.text or "").strip(), (i.get("schemeID") or "").strip()))
    for g in el.findall("ram:GlobalID", NS):
        p.ids.append(((g.text or "").strip(), (g.get("schemeID") or "").strip()))
    p.legal_id = r.text(el, "ram:SpecifiedLegalOrganization/ram:ID")
    p.legal_id_scheme = r.attr(el, "ram:SpecifiedLegalOrganization/ram:ID", "schemeID")
    p.trading_name = r.text(el, "ram:SpecifiedLegalOrganization/ram:TradingBusinessName")
    p.legal_info = r.text(el, "ram:Description")
    c = el.find("ram:DefinedTradeContact", NS)
    if c is not None:
        p.contact = Contact(name=r.text(c, "ram:PersonName") or r.text(c, "ram:DepartmentName"),
                            phone=r.text(c, "ram:TelephoneUniversalCommunication/ram:CompleteNumber"),
                            email=r.text(c, "ram:EmailURIUniversalCommunication/ram:URIID"))
    p.address = _cii_address(r, el.find("ram:PostalTradeAddress", NS))
    p.endpoint = r.text(el, "ram:URIUniversalCommunication/ram:URIID")
    p.endpoint_scheme = r.attr(el, "ram:URIUniversalCommunication/ram:URIID", "schemeID")
    for tr in el.findall("ram:SpecifiedTaxRegistration/ram:ID", NS):
        if (tr.get("schemeID") or "").upper() == "VA":
            p.vat_id = (tr.text or "").strip()
        else:
            p.tax_id = (tr.text or "").strip()
    return p


def _cii_ac(r: _Reader, el: ET.Element, label: str) -> AllowanceCharge:
    return AllowanceCharge(
        is_charge=r.text(el, "ram:ChargeIndicator/udt:Indicator").lower() == "true",
        amount=r.num(el, "ram:ActualAmount", label + " amount"), base=r.num(el, "ram:BasisAmount", label + " base"),
        percent=r.num(el, "ram:CalculationPercent", label + " percent"), reason=r.text(el, "ram:Reason"),
        reason_code=r.text(el, "ram:ReasonCode"), vat_cat=r.text(el, "ram:CategoryTradeTax/ram:CategoryCode"),
        vat_rate=r.num(el, "ram:CategoryTradeTax/ram:RateApplicablePercent", label + " VAT rate"))


def _parse_cii(root: ET.Element, doc: Invoice) -> None:
    r = _Reader(doc)
    doc.syntax = "cii"
    doc.kind = "Invoice"
    ctx = root.find("rsm:ExchangedDocumentContext", NS)
    doc.customization = r.text(ctx, "ram:GuidelineSpecifiedDocumentContextParameter/ram:ID")
    doc.profile_id = r.text(ctx, "ram:BusinessProcessSpecifiedDocumentContextParameter/ram:ID")
    ed = root.find("rsm:ExchangedDocument", NS)
    doc.number = r.text(ed, "ram:ID")
    doc.type_code = r.text(ed, "ram:TypeCode")
    doc.issue_date = _cii_date(r, ed, "ram:IssueDateTime", "BT-2")
    if ed is not None:
        for n in ed.findall("ram:IncludedNote", NS):
            doc.notes.append(r.text(n, "ram:Content"))
    sc = root.find("rsm:SupplyChainTradeTransaction", NS)
    if sc is None:
        raise EInvoiceError("not_an_invoice", "The XML has no SupplyChainTradeTransaction.", "Check that the file is a CII e-invoice.")
    ag = sc.find("ram:ApplicableHeaderTradeAgreement", NS)
    dl = sc.find("ram:ApplicableHeaderTradeDelivery", NS)
    st = sc.find("ram:ApplicableHeaderTradeSettlement", NS)
    doc.buyer_reference = r.text(ag, "ram:BuyerReference")
    doc.seller = _cii_party(r, ag.find("ram:SellerTradeParty", NS) if ag is not None else None)
    doc.buyer = _cii_party(r, ag.find("ram:BuyerTradeParty", NS) if ag is not None else None)
    doc.tax_rep = _cii_party(r, ag.find("ram:SellerTaxRepresentativeTradeParty", NS) if ag is not None else None)
    doc.sales_order_ref = r.text(ag, "ram:SellerOrderReferencedDocument/ram:IssuerAssignedID")
    doc.order_ref = r.text(ag, "ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID")
    doc.contract_ref = r.text(ag, "ram:ContractReferencedDocument/ram:IssuerAssignedID")
    doc.project_ref = r.text(ag, "ram:SpecifiedProcuringProject/ram:ID")
    if ag is not None:
        for a in ag.findall("ram:AdditionalReferencedDocument", NS):
            code = r.text(a, "ram:TypeCode")
            if code == "130":
                doc.invoiced_object = r.text(a, "ram:IssuerAssignedID")
                continue
            if code == "50":
                doc.tender_ref = r.text(a, "ram:IssuerAssignedID")
                continue
            emb = a.find("ram:AttachmentBinaryObject", NS)
            doc.attachments.append(Attachment(
                ref_id=r.text(a, "ram:IssuerAssignedID"), description=r.text(a, "ram:Name"), uri=r.text(a, "ram:URIID"),
                mime=(emb.get("mimeCode") or "") if emb is not None else "", filename=(emb.get("filename") or "") if emb is not None else "",
                has_data=emb is not None and bool((emb.text or "").strip()), type_code=code))
    if dl is not None:
        ship = dl.find("ram:ShipToTradeParty", NS)
        ev_date = _cii_date(r, dl, "ram:ActualDeliverySupplyChainEvent/ram:OccurrenceDateTime", "BT-72")
        if ship is not None or ev_date:
            sp = _cii_party(r, ship)
            doc.delivery = Delivery(present=True, name=sp.name, date=ev_date, address=sp.address,
                                    location_id=sp.ids[0][0] if sp.ids else "", location_scheme=sp.ids[0][1] if sp.ids else "")
        doc.despatch_ref = r.text(dl, "ram:DespatchAdviceReferencedDocument/ram:IssuerAssignedID")
        doc.receiving_ref = r.text(dl, "ram:ReceivingAdviceReferencedDocument/ram:IssuerAssignedID")
    if st is not None:
        doc.currency = r.text(st, "ram:InvoiceCurrencyCode")
        doc.tax_currency = r.text(st, "ram:TaxCurrencyCode")
        doc.creditor_id = r.text(st, "ram:CreditorReferenceID")
        remit = r.text(st, "ram:PaymentReference")
        doc.payee = _cii_party(r, st.find("ram:PayeeTradeParty", NS))
        doc.period_start = _cii_date(r, st, "ram:BillingSpecifiedPeriod/ram:StartDateTime", "BT-73")
        doc.period_end = _cii_date(r, st, "ram:BillingSpecifiedPeriod/ram:EndDateTime", "BT-74")
        for pm in st.findall("ram:SpecifiedTradeSettlementPaymentMeans", NS):
            pay = Payment(means_code=r.text(pm, "ram:TypeCode"), means_text=r.text(pm, "ram:Information"), remittance=remit,
                          card_id=r.text(pm, "ram:ApplicableTradeSettlementFinancialCard/ram:ID"),
                          card_holder=r.text(pm, "ram:ApplicableTradeSettlementFinancialCard/ram:CardholderName"),
                          debited_iban=r.text(pm, "ram:PayerPartyDebtorFinancialAccount/ram:IBANID"))
            fa = pm.find("ram:PayeePartyCreditorFinancialAccount", NS)
            if fa is not None:
                pay.accounts.append(PayAccount(iban=r.text(fa, "ram:IBANID") or r.text(fa, "ram:ProprietaryID"), name=r.text(fa, "ram:AccountName"),
                                               bic=r.text(pm, "ram:PayeeSpecifiedCreditorFinancialInstitution/ram:BICID")))
            doc.payments.append(pay)
        for tx in st.findall("ram:ApplicableTradeTax", NS):
            doc.vat.append(VatBreak(category=r.text(tx, "ram:CategoryCode"), rate=r.num(tx, "ram:RateApplicablePercent", "BT-119"),
                                    taxable=r.num(tx, "ram:BasisAmount", "BT-116"), tax=r.num(tx, "ram:CalculatedAmount", "BT-117"),
                                    reason=r.text(tx, "ram:ExemptionReason"), reason_code=r.text(tx, "ram:ExemptionReasonCode")))
            if r.text(tx, "ram:DueDateTypeCode") and not doc.tax_point_code:
                doc.tax_point_code = r.text(tx, "ram:DueDateTypeCode")
        for ac in st.findall("ram:SpecifiedTradeAllowanceCharge", NS):
            x = _cii_ac(r, ac, "document allowance/charge")
            (doc.charges if x.is_charge else doc.allowances).append(x)
        pt = st.find("ram:SpecifiedTradePaymentTerms", NS)
        if pt is not None:
            doc.payment_terms = r.raw(pt, "ram:Description")
            doc.due_date = _cii_date(r, pt, "ram:DueDateDateTime", "BT-9")
            mandate = r.text(pt, "ram:DirectDebitMandateID")
            if mandate:
                if doc.payments:
                    doc.payments[0].mandate_id = mandate
                else:
                    doc.payments.append(Payment(mandate_id=mandate))
        ms = st.find("ram:SpecifiedTradeSettlementHeaderMonetarySummation", NS)
        if ms is not None:
            T = doc.totals
            T.lines = r.num(ms, "ram:LineTotalAmount", "BT-106")
            T.charges = r.num(ms, "ram:ChargeTotalAmount", "BT-108")
            T.allowances = r.num(ms, "ram:AllowanceTotalAmount", "BT-107")
            T.net = r.num(ms, "ram:TaxBasisTotalAmount", "BT-109")
            for ta in ms.findall("ram:TaxTotalAmount", NS):
                v = to_decimal((ta.text or "").strip())
                if v is None:
                    doc.issues.append(("bad_number", "BT-110: '%s' is not a valid decimal number" % (ta.text or "")[:40]))
                    continue
                cur = ta.get("currencyID") or ""
                if doc.tax_currency and cur == doc.tax_currency and cur != doc.currency:
                    T.vat_acc = v
                elif T.vat is None:
                    T.vat = v
            T.rounding = r.num(ms, "ram:RoundingAmount", "BT-114")
            T.gross = r.num(ms, "ram:GrandTotalAmount", "BT-112")
            T.prepaid = r.num(ms, "ram:TotalPrepaidAmount", "BT-113")
            T.payable = r.num(ms, "ram:DuePayableAmount", "BT-115")
        for ir in st.findall("ram:InvoiceReferencedDocument", NS):
            doc.preceding.append((r.text(ir, "ram:IssuerAssignedID"), _cii_date(r, ir, "ram:FormattedIssueDateTime", "BT-26")))
        doc.buyer_accounting_ref = r.text(st, "ram:ReceivableSpecifiedTradeAccountingAccount/ram:ID")
    for le in sc.findall("ram:IncludedSupplyChainTradeLineItem", NS):
        ln = Line(id=r.text(le, "ram:AssociatedDocumentLineDocument/ram:LineID"), note=r.text(le, "ram:AssociatedDocumentLineDocument/ram:IncludedNote/ram:Content"))
        prod = le.find("ram:SpecifiedTradeProduct", NS)
        ln.name = r.text(prod, "ram:Name")
        ln.description = r.text(prod, "ram:Description")
        ln.seller_item_id = r.text(prod, "ram:SellerAssignedID")
        ln.buyer_item_id = r.text(prod, "ram:BuyerAssignedID")
        ln.std_id = r.text(prod, "ram:GlobalID")
        ln.std_scheme = r.attr(prod, "ram:GlobalID", "schemeID")
        ln.class_code = r.text(prod, "ram:DesignatedProductClassification/ram:ClassCode")
        ln.class_scheme = r.attr(prod, "ram:DesignatedProductClassification/ram:ClassCode", "listID")
        ln.origin_country = r.text(prod, "ram:OriginTradeCountry/ram:ID")
        if prod is not None:
            for ap in prod.findall("ram:ApplicableProductCharacteristic", NS):
                ln.attributes.append((r.text(ap, "ram:Description"), r.text(ap, "ram:Value")))
        la = le.find("ram:SpecifiedLineTradeAgreement", NS)
        ln.order_line_ref = r.text(la, "ram:BuyerOrderReferencedDocument/ram:LineID")
        ln.price = r.num(la, "ram:NetPriceProductTradePrice/ram:ChargeAmount", "BT-146")
        ln.price_base_qty = r.num(la, "ram:NetPriceProductTradePrice/ram:BasisQuantity", "BT-149")
        ln.price_base_unit = r.attr(la, "ram:NetPriceProductTradePrice/ram:BasisQuantity", "unitCode")
        ln.price_gross = r.num(la, "ram:GrossPriceProductTradePrice/ram:ChargeAmount", "BT-148")
        ln.price_discount = r.num(la, "ram:GrossPriceProductTradePrice/ram:AppliedTradeAllowanceCharge/ram:ActualAmount", "BT-147")
        ld = le.find("ram:SpecifiedLineTradeDelivery", NS)
        ln.quantity = r.num(ld, "ram:BilledQuantity", "BT-129")
        ln.unit = r.attr(ld, "ram:BilledQuantity", "unitCode")
        ls = le.find("ram:SpecifiedLineTradeSettlement", NS)
        ln.vat_cat = r.text(ls, "ram:ApplicableTradeTax/ram:CategoryCode")
        ln.vat_rate = r.num(ls, "ram:ApplicableTradeTax/ram:RateApplicablePercent", "BT-152")
        ln.period_start = _cii_date(r, ls, "ram:BillingSpecifiedPeriod/ram:StartDateTime", "BT-134")
        ln.period_end = _cii_date(r, ls, "ram:BillingSpecifiedPeriod/ram:EndDateTime", "BT-135")
        ln.net = r.num(ls, "ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount", "BT-131")
        ln.accounting_ref = r.text(ls, "ram:ReceivableSpecifiedTradeAccountingAccount/ram:ID")
        if ls is not None:
            for ac in ls.findall("ram:SpecifiedTradeAllowanceCharge", NS):
                x = _cii_ac(r, ac, "line allowance/charge")
                (ln.charges if x.is_charge else ln.allowances).append(x)
            ao = ls.find("ram:AdditionalReferencedDocument", NS)
            if ao is not None and r.text(ao, "ram:TypeCode") == "130":
                ln.object_id = r.text(ao, "ram:IssuerAssignedID")
                ln.object_scheme = r.attr(ao, "ram:ReferenceTypeCode", "") or r.text(ao, "ram:ReferenceTypeCode")
        doc.lines.append(ln)
    # CII documents only mark a credit note by type code
    if doc.type_code in ("381", "396", "261", "262", "81", "83"):
        doc.kind = "CreditNote"


def parse_root(root: ET.Element) -> Invoice:
    """Turn a parsed XML root into the common model. Raises EInvoiceError for unsupported roots."""
    name = local(root.tag)
    ns = root.tag[1:].split("}")[0] if root.tag.startswith("{") else ""
    doc = Invoice()
    if name == "CrossIndustryDocument":
        raise EInvoiceError("legacy_zugferd1", "This is ZUGFeRD 1.0 (CrossIndustryDocument). That format is outdated and is not checked by this plugin.",
                            "Ask the sender for a ZUGFeRD 2.x or Factur-X invoice, or an XRechnung.")
    if name in ("Invoice", "CreditNote") and ns in (UBL_INVOICE, UBL_CREDIT):
        _parse_ubl(root, doc)
    elif name == "CrossIndustryInvoice" and ns == NS["rsm"]:
        _parse_cii(root, doc)
    else:
        raise EInvoiceError("not_an_invoice", "The XML root <%s> is not a UBL 2.1 Invoice or CreditNote or a CII CrossIndustryInvoice." % name,
                            "Check that the file is an EN 16931 e-invoice.")
    cid = doc.customization
    if doc.syntax == "cii":
        low = cid.lower()
        if low.endswith(":minimum"):
            doc.cii_profile = "MINIMUM"
        elif low.endswith(":basicwl"):
            doc.cii_profile = "BASIC WL"
    return doc
