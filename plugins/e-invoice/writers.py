"""Writers: common model to UBL 2.1 and UN/CEFACT CII D16B XML (element order follows the XSD sequences)."""
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional
from xml.sax.saxutils import escape, quoteattr

from .model import Address, AllowanceCharge, Invoice, Line, Party, fmt_amount, fmt_plain, decimals_of


class N:
    """A tiny XML node: tag with prefix, optional text, attributes and children."""

    __slots__ = ("tag", "text", "attrs", "kids")

    def __init__(self, tag: str, text: Optional[str] = None, attrs: Optional[dict] = None, *kids):
        self.tag = tag
        self.text = text
        self.attrs = attrs or {}
        self.kids: List["N"] = [k for k in kids if k is not None]

    def add(self, *kids) -> "N":
        self.kids.extend(k for k in kids if k is not None)
        return self

    def render(self, depth: int = 0) -> str:
        pad = "  " * depth
        attrs = "".join(" %s=%s" % (k, quoteattr(v)) for k, v in self.attrs.items() if v not in (None, ""))
        if not self.kids:
            if self.text is None or self.text == "":
                return "%s<%s%s/>\n" % (pad, self.tag, attrs)
            return "%s<%s%s>%s</%s>\n" % (pad, self.tag, attrs, escape(self.text), self.tag)
        inner = "".join(k.render(depth + 1) for k in self.kids)
        return "%s<%s%s>\n%s%s</%s>\n" % (pad, self.tag, attrs, inner, pad, self.tag)


def T(tag: str, text, **attrs) -> Optional[N]:
    """Text element; None or empty text gives None (element is left out)."""
    if text is None or text == "":
        return None
    return N(tag, str(text), attrs)


def amt(value: Optional[Decimal]) -> Optional[str]:
    return None if value is None else fmt_amount(value, 2)


def price_text(value: Optional[Decimal]) -> Optional[str]:
    if value is None:
        return None
    return fmt_amount(value, max(2, decimals_of(value)))


def qty_text(value: Optional[Decimal]) -> Optional[str]:
    return None if value is None else fmt_plain(value) if "." in format(value, "f") else format(value, "f")


def pct_text(value: Optional[Decimal]) -> Optional[str]:
    if value is None:
        return None
    return fmt_amount(value, max(2, decimals_of(value))) if decimals_of(value) > 0 else fmt_amount(value, 2)


# ============================================================================== UBL

UBL_NS = {
    "Invoice": "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "CreditNote": "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2",
}


def _u_addr(a: Address, tag: str = "cac:PostalAddress") -> N:
    n = N(tag)
    n.add(T("cbc:StreetName", a.street), T("cbc:AdditionalStreetName", a.street2), T("cbc:CityName", a.city), T("cbc:PostalZone", a.postcode),
          T("cbc:CountrySubentity", a.subdivision))
    if a.street3:
        n.add(N("cac:AddressLine", None, None, T("cbc:Line", a.street3)))
    if a.country:
        n.add(N("cac:Country", None, None, T("cbc:IdentificationCode", a.country)))
    return n


def _u_party(p: Party, creditor_id: str = "") -> N:
    n = N("cac:Party")
    if p.endpoint:
        n.add(N("cbc:EndpointID", p.endpoint, {"schemeID": p.endpoint_scheme}))
    for pid, scheme in p.ids:
        n.add(N("cac:PartyIdentification", None, None, N("cbc:ID", pid, {"schemeID": scheme})))
    if creditor_id:
        n.add(N("cac:PartyIdentification", None, None, N("cbc:ID", creditor_id, {"schemeID": "SEPA"})))
    if p.trading_name:
        n.add(N("cac:PartyName", None, None, T("cbc:Name", p.trading_name)))
    if p.address.present():
        n.add(_u_addr(p.address))
    if p.vat_id:
        n.add(N("cac:PartyTaxScheme", None, None, T("cbc:CompanyID", p.vat_id), N("cac:TaxScheme", None, None, T("cbc:ID", "VAT"))))
    if p.tax_id:
        n.add(N("cac:PartyTaxScheme", None, None, T("cbc:CompanyID", p.tax_id), N("cac:TaxScheme", None, None, T("cbc:ID", "FC"))))
    if p.name or p.legal_id or p.legal_info:
        n.add(N("cac:PartyLegalEntity", None, None, T("cbc:RegistrationName", p.name),
                N("cbc:CompanyID", p.legal_id, {"schemeID": p.legal_id_scheme}) if p.legal_id else None, T("cbc:CompanyLegalForm", p.legal_info)))
    if p.contact.present():
        n.add(N("cac:Contact", None, None, T("cbc:Name", p.contact.name), T("cbc:Telephone", p.contact.phone), T("cbc:ElectronicMail", p.contact.email)))
    return n


def _u_ac(ac: AllowanceCharge, cur: str, doc_level: bool) -> N:
    n = N("cac:AllowanceCharge", None, None, T("cbc:ChargeIndicator", "true" if ac.is_charge else "false"),
          T("cbc:AllowanceChargeReasonCode", ac.reason_code), T("cbc:AllowanceChargeReason", ac.reason),
          T("cbc:MultiplierFactorNumeric", pct_text(ac.percent) if ac.percent is not None else None),
          N("cbc:Amount", amt(ac.amount), {"currencyID": cur}),
          N("cbc:BaseAmount", amt(ac.base), {"currencyID": cur}) if ac.base is not None else None)
    if doc_level:
        n.add(N("cac:TaxCategory", None, None, T("cbc:ID", ac.vat_cat), T("cbc:Percent", pct_text(ac.vat_rate)), N("cac:TaxScheme", None, None, T("cbc:ID", "VAT"))))
    return n


def to_ubl(doc: Invoice) -> str:
    credit = doc.kind == "CreditNote"
    root_name = "CreditNote" if credit else "Invoice"
    cur = doc.currency
    root = N(root_name, None, {"xmlns": UBL_NS[root_name], "xmlns:cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
                              "xmlns:cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"})
    root.add(T("cbc:CustomizationID", doc.customization), T("cbc:ProfileID", doc.profile_id), T("cbc:ID", doc.number), T("cbc:IssueDate", doc.issue_date))
    if not credit:
        root.add(T("cbc:DueDate", doc.due_date))
    root.add(T("cbc:CreditNoteTypeCode" if credit else "cbc:InvoiceTypeCode", doc.type_code))
    for n in doc.notes:
        root.add(T("cbc:Note", n))
    root.add(T("cbc:TaxPointDate", doc.tax_point_date), T("cbc:DocumentCurrencyCode", cur), T("cbc:TaxCurrencyCode", doc.tax_currency),
             T("cbc:AccountingCost", doc.buyer_accounting_ref), T("cbc:BuyerReference", doc.buyer_reference))
    if doc.period_start or doc.period_end or doc.tax_point_code:
        root.add(N("cac:InvoicePeriod", None, None, T("cbc:StartDate", doc.period_start), T("cbc:EndDate", doc.period_end), T("cbc:DescriptionCode", doc.tax_point_code)))
    if doc.order_ref or doc.sales_order_ref:
        root.add(N("cac:OrderReference", None, None, T("cbc:ID", doc.order_ref or "NA"), T("cbc:SalesOrderID", doc.sales_order_ref)))
    for num, d in doc.preceding:
        root.add(N("cac:BillingReference", None, None, N("cac:InvoiceDocumentReference", None, None, T("cbc:ID", num), T("cbc:IssueDate", d))))
    if doc.despatch_ref:
        root.add(N("cac:DespatchDocumentReference", None, None, T("cbc:ID", doc.despatch_ref)))
    if doc.receiving_ref:
        root.add(N("cac:ReceiptDocumentReference", None, None, T("cbc:ID", doc.receiving_ref)))
    if doc.tender_ref:
        root.add(N("cac:OriginatorDocumentReference", None, None, T("cbc:ID", doc.tender_ref)))
    if doc.contract_ref:
        root.add(N("cac:ContractDocumentReference", None, None, T("cbc:ID", doc.contract_ref)))
    if doc.invoiced_object:
        root.add(N("cac:AdditionalDocumentReference", None, None, T("cbc:ID", doc.invoiced_object), T("cbc:DocumentTypeCode", "130")))
    if doc.project_ref:
        root.add(N("cac:ProjectReference", None, None, T("cbc:ID", doc.project_ref)))
    root.add(N("cac:AccountingSupplierParty", None, None, _u_party(doc.seller, doc.creditor_id)))
    root.add(N("cac:AccountingCustomerParty", None, None, _u_party(doc.buyer)))
    if doc.payee.present:
        root.add(N("cac:PayeeParty", None, None, *[N("cac:PartyIdentification", None, None, N("cbc:ID", i, {"schemeID": s})) for i, s in doc.payee.ids],
                   N("cac:PartyName", None, None, T("cbc:Name", doc.payee.name)),
                   N("cac:PartyLegalEntity", None, None, N("cbc:CompanyID", doc.payee.legal_id, {"schemeID": doc.payee.legal_id_scheme})) if doc.payee.legal_id else None))
    if doc.tax_rep.present:
        root.add(N("cac:TaxRepresentativeParty", None, None, N("cac:PartyName", None, None, T("cbc:Name", doc.tax_rep.name)), _u_addr(doc.tax_rep.address),
                   N("cac:PartyTaxScheme", None, None, T("cbc:CompanyID", doc.tax_rep.vat_id), N("cac:TaxScheme", None, None, T("cbc:ID", "VAT")))))
    d = doc.delivery
    if d.present:
        loc = None
        if d.location_id or d.address.present():
            loc = N("cac:DeliveryLocation", None, None, N("cbc:ID", d.location_id, {"schemeID": d.location_scheme}) if d.location_id else None,
                    _u_addr(d.address, "cac:Address") if d.address.present() else None)
        root.add(N("cac:Delivery", None, None, T("cbc:ActualDeliveryDate", d.date), loc,
                   N("cac:DeliveryParty", None, None, N("cac:PartyName", None, None, T("cbc:Name", d.name))) if d.name else None))
    for i, p in enumerate(doc.payments):
        pm = N("cac:PaymentMeans", None, None, N("cbc:PaymentMeansCode", p.means_code, {"name": p.means_text}))
        if credit and doc.due_date and i == 0:
            pm.add(T("cbc:PaymentDueDate", doc.due_date))
        pm.add(T("cbc:PaymentID", p.remittance))
        if p.card_id:
            pm.add(N("cac:CardAccount", None, None, T("cbc:PrimaryAccountNumberID", p.card_id), T("cbc:NetworkID", "mapped-from-cii"), T("cbc:HolderName", p.card_holder)))
        for a in p.accounts:
            pm.add(N("cac:PayeeFinancialAccount", None, None, T("cbc:ID", a.iban), T("cbc:Name", a.name),
                     N("cac:FinancialInstitutionBranch", None, None, T("cbc:ID", a.bic)) if a.bic else None))
        if p.mandate_id or p.debited_iban:
            pm.add(N("cac:PaymentMandate", None, None, T("cbc:ID", p.mandate_id),
                     N("cac:PayerFinancialAccount", None, None, T("cbc:ID", p.debited_iban)) if p.debited_iban else None))
        root.add(pm)
    if credit and doc.due_date and not doc.payments:
        root.add(N("cac:PaymentMeans", None, None, T("cbc:PaymentMeansCode", "ZZZ"), T("cbc:PaymentDueDate", doc.due_date)))
    if doc.payment_terms:
        root.add(N("cac:PaymentTerms", None, None, T("cbc:Note", doc.payment_terms)))
    for ac in doc.allowances + doc.charges:
        root.add(_u_ac(ac, cur, True))
    tt = N("cac:TaxTotal", None, None, N("cbc:TaxAmount", amt(doc.totals.vat), {"currencyID": cur}))
    for v in doc.vat:
        tt.add(N("cac:TaxSubtotal", None, None, N("cbc:TaxableAmount", amt(v.taxable), {"currencyID": cur}), N("cbc:TaxAmount", amt(v.tax), {"currencyID": cur}),
                 N("cac:TaxCategory", None, None, T("cbc:ID", v.category), T("cbc:Percent", pct_text(v.rate)), T("cbc:TaxExemptionReasonCode", v.reason_code),
                   T("cbc:TaxExemptionReason", v.reason), N("cac:TaxScheme", None, None, T("cbc:ID", "VAT")))))
    root.add(tt)
    if doc.totals.vat_acc is not None and doc.tax_currency:
        root.add(N("cac:TaxTotal", None, None, N("cbc:TaxAmount", amt(doc.totals.vat_acc), {"currencyID": doc.tax_currency})))
    t = doc.totals
    root.add(N("cac:LegalMonetaryTotal", None, None,
               N("cbc:LineExtensionAmount", amt(t.lines), {"currencyID": cur}), N("cbc:TaxExclusiveAmount", amt(t.net), {"currencyID": cur}),
               N("cbc:TaxInclusiveAmount", amt(t.gross), {"currencyID": cur}),
               N("cbc:AllowanceTotalAmount", amt(t.allowances), {"currencyID": cur}) if t.allowances is not None else None,
               N("cbc:ChargeTotalAmount", amt(t.charges), {"currencyID": cur}) if t.charges is not None else None,
               N("cbc:PrepaidAmount", amt(t.prepaid), {"currencyID": cur}) if t.prepaid is not None else None,
               N("cbc:PayableRoundingAmount", amt(t.rounding), {"currencyID": cur}) if t.rounding is not None else None,
               N("cbc:PayableAmount", amt(t.payable), {"currencyID": cur})))
    for ln in doc.lines:
        root.add(_u_line(ln, cur, credit))
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + root.render()


def _u_line(ln: Line, cur: str, credit: bool) -> N:
    n = N("cac:CreditNoteLine" if credit else "cac:InvoiceLine")
    n.add(T("cbc:ID", ln.id), T("cbc:Note", ln.note), N("cbc:CreditedQuantity" if credit else "cbc:InvoicedQuantity", qty_text(ln.quantity), {"unitCode": ln.unit}),
          N("cbc:LineExtensionAmount", amt(ln.net), {"currencyID": cur}), T("cbc:AccountingCost", ln.accounting_ref))
    if ln.period_start or ln.period_end:
        n.add(N("cac:InvoicePeriod", None, None, T("cbc:StartDate", ln.period_start), T("cbc:EndDate", ln.period_end)))
    if ln.order_line_ref:
        n.add(N("cac:OrderLineReference", None, None, T("cbc:LineID", ln.order_line_ref)))
    if ln.object_id:
        n.add(N("cac:DocumentReference", None, None, N("cbc:ID", ln.object_id, {"schemeID": ln.object_scheme}), T("cbc:DocumentTypeCode", "130")))
    for ac in ln.allowances + ln.charges:
        n.add(_u_ac(ac, cur, False))
    item = N("cac:Item", None, None, T("cbc:Description", ln.description), T("cbc:Name", ln.name))
    if ln.buyer_item_id:
        item.add(N("cac:BuyersItemIdentification", None, None, T("cbc:ID", ln.buyer_item_id)))
    if ln.seller_item_id:
        item.add(N("cac:SellersItemIdentification", None, None, T("cbc:ID", ln.seller_item_id)))
    if ln.std_id:
        item.add(N("cac:StandardItemIdentification", None, None, N("cbc:ID", ln.std_id, {"schemeID": ln.std_scheme})))
    if ln.origin_country:
        item.add(N("cac:OriginCountry", None, None, T("cbc:IdentificationCode", ln.origin_country)))
    if ln.class_code:
        item.add(N("cac:CommodityClassification", None, None, N("cbc:ItemClassificationCode", ln.class_code, {"listID": ln.class_scheme})))
    item.add(N("cac:ClassifiedTaxCategory", None, None, T("cbc:ID", ln.vat_cat), T("cbc:Percent", pct_text(ln.vat_rate)), N("cac:TaxScheme", None, None, T("cbc:ID", "VAT"))))
    for name, val in ln.attributes:
        item.add(N("cac:AdditionalItemProperty", None, None, T("cbc:Name", name), T("cbc:Value", val)))
    n.add(item)
    price = N("cac:Price", None, None, N("cbc:PriceAmount", price_text(ln.price), {"currencyID": cur}))
    if ln.price_base_qty is not None:
        price.add(N("cbc:BaseQuantity", qty_text(ln.price_base_qty), {"unitCode": ln.price_base_unit or ln.unit}))
    if ln.price_discount is not None and ln.price_gross is not None:
        price.add(N("cac:AllowanceCharge", None, None, T("cbc:ChargeIndicator", "false"), N("cbc:Amount", price_text(ln.price_discount), {"currencyID": cur}),
                    N("cbc:BaseAmount", price_text(ln.price_gross), {"currencyID": cur})))
    n.add(price)
    return n


# ============================================================================== CII

CII_NS = {
    "xmlns:rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "xmlns:ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "xmlns:qdt": "urn:un:unece:uncefact:data:standard:QualifiedDataType:100",
    "xmlns:udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
    "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
}


def _c_date(tag: str, value: str, qualified: bool = False) -> Optional[N]:
    if not value:
        return None
    return N(tag, None, None, N("qdt:DateTimeString" if qualified else "udt:DateTimeString", value.replace("-", ""), {"format": "102"}))


def _c_addr(a: Address) -> N:
    return N("ram:PostalTradeAddress", None, None, T("ram:PostcodeCode", a.postcode), T("ram:LineOne", a.street), T("ram:LineTwo", a.street2),
             T("ram:LineThree", a.street3), T("ram:CityName", a.city), T("ram:CountryID", a.country), T("ram:CountrySubDivisionName", a.subdivision))


def _c_party(p: Party, tag: str) -> N:
    n = N(tag)
    for pid, scheme in p.ids:
        if scheme:
            n.add(N("ram:GlobalID", pid, {"schemeID": scheme}))
        else:
            n.add(N("ram:ID", pid))
    n.add(T("ram:Name", p.name), T("ram:Description", p.legal_info))
    if p.legal_id or p.trading_name:
        n.add(N("ram:SpecifiedLegalOrganization", None, None, N("ram:ID", p.legal_id, {"schemeID": p.legal_id_scheme}) if p.legal_id else None,
                T("ram:TradingBusinessName", p.trading_name)))
    if p.contact.present():
        n.add(N("ram:DefinedTradeContact", None, None, T("ram:PersonName", p.contact.name),
                N("ram:TelephoneUniversalCommunication", None, None, T("ram:CompleteNumber", p.contact.phone)) if p.contact.phone else None,
                N("ram:EmailURIUniversalCommunication", None, None, T("ram:URIID", p.contact.email)) if p.contact.email else None))
    if p.address.present():
        n.add(_c_addr(p.address))
    if p.endpoint:
        n.add(N("ram:URIUniversalCommunication", None, None, N("ram:URIID", p.endpoint, {"schemeID": p.endpoint_scheme})))
    if p.vat_id:
        n.add(N("ram:SpecifiedTaxRegistration", None, None, N("ram:ID", p.vat_id, {"schemeID": "VA"})))
    if p.tax_id:
        n.add(N("ram:SpecifiedTaxRegistration", None, None, N("ram:ID", p.tax_id, {"schemeID": "FC"})))
    return n


def _c_ac(ac: AllowanceCharge, doc_level: bool) -> N:
    n = N("ram:SpecifiedTradeAllowanceCharge", None, None,
          N("ram:ChargeIndicator", None, None, T("udt:Indicator", "true" if ac.is_charge else "false")),
          T("ram:CalculationPercent", pct_text(ac.percent) if ac.percent is not None else None), T("ram:BasisAmount", amt(ac.base)),
          T("ram:ActualAmount", amt(ac.amount)), T("ram:ReasonCode", ac.reason_code), T("ram:Reason", ac.reason))
    if doc_level:
        n.add(N("ram:CategoryTradeTax", None, None, T("ram:TypeCode", "VAT"), T("ram:CategoryCode", ac.vat_cat), T("ram:RateApplicablePercent", pct_text(ac.vat_rate))))
    return n


def to_cii(doc: Invoice) -> str:
    cur = doc.currency
    root = N("rsm:CrossIndustryInvoice", None, dict(CII_NS))
    ctx = N("rsm:ExchangedDocumentContext", None, None)
    if doc.profile_id:
        ctx.add(N("ram:BusinessProcessSpecifiedDocumentContextParameter", None, None, T("ram:ID", doc.profile_id)))
    ctx.add(N("ram:GuidelineSpecifiedDocumentContextParameter", None, None, T("ram:ID", doc.customization)))
    root.add(ctx)
    ed = N("rsm:ExchangedDocument", None, None, T("ram:ID", doc.number), T("ram:TypeCode", doc.type_code), _c_date("ram:IssueDateTime", doc.issue_date))
    for note in doc.notes:
        ed.add(N("ram:IncludedNote", None, None, T("ram:Content", note)))
    root.add(ed)
    sc = N("rsm:SupplyChainTradeTransaction")
    for ln in doc.lines:
        sc.add(_c_line(ln, doc))
    ag = N("ram:ApplicableHeaderTradeAgreement", None, None, T("ram:BuyerReference", doc.buyer_reference), _c_party(doc.seller, "ram:SellerTradeParty"),
           _c_party(doc.buyer, "ram:BuyerTradeParty"))
    if doc.tax_rep.present:
        ag.add(_c_party(doc.tax_rep, "ram:SellerTaxRepresentativeTradeParty"))
    if doc.sales_order_ref:
        ag.add(N("ram:SellerOrderReferencedDocument", None, None, T("ram:IssuerAssignedID", doc.sales_order_ref)))
    if doc.order_ref:
        ag.add(N("ram:BuyerOrderReferencedDocument", None, None, T("ram:IssuerAssignedID", doc.order_ref)))
    if doc.contract_ref:
        ag.add(N("ram:ContractReferencedDocument", None, None, T("ram:IssuerAssignedID", doc.contract_ref)))
    if doc.invoiced_object:
        ag.add(N("ram:AdditionalReferencedDocument", None, None, T("ram:IssuerAssignedID", doc.invoiced_object), T("ram:TypeCode", "130")))
    if doc.tender_ref:
        ag.add(N("ram:AdditionalReferencedDocument", None, None, T("ram:IssuerAssignedID", doc.tender_ref), T("ram:TypeCode", "50")))
    if doc.project_ref:
        ag.add(N("ram:SpecifiedProcuringProject", None, None, T("ram:ID", doc.project_ref), T("ram:Name", "Project")))
    sc.add(ag)
    dl = N("ram:ApplicableHeaderTradeDelivery")
    d = doc.delivery
    if d.present and (d.name or d.address.present() or d.location_id):
        ship = N("ram:ShipToTradeParty", None, None)
        if d.location_id:
            ship.add(N("ram:ID", d.location_id) if not d.location_scheme else N("ram:GlobalID", d.location_id, {"schemeID": d.location_scheme}))
        ship.add(T("ram:Name", d.name))
        if d.address.present():
            ship.add(_c_addr(d.address))
        dl.add(ship)
    if d.date:
        dl.add(N("ram:ActualDeliverySupplyChainEvent", None, None, _c_date("ram:OccurrenceDateTime", d.date)))
    if doc.despatch_ref:
        dl.add(N("ram:DespatchAdviceReferencedDocument", None, None, T("ram:IssuerAssignedID", doc.despatch_ref)))
    if doc.receiving_ref:
        dl.add(N("ram:ReceivingAdviceReferencedDocument", None, None, T("ram:IssuerAssignedID", doc.receiving_ref)))
    sc.add(dl)
    st = N("ram:ApplicableHeaderTradeSettlement", None, None, T("ram:CreditorReferenceID", doc.creditor_id),
           T("ram:PaymentReference", doc.payments[0].remittance if doc.payments else ""), T("ram:TaxCurrencyCode", doc.tax_currency), T("ram:InvoiceCurrencyCode", cur))
    if doc.payee.present:
        st.add(N("ram:PayeeTradeParty", None, None, *[N("ram:ID", i) for i, s in doc.payee.ids if not s], *[N("ram:GlobalID", i, {"schemeID": s}) for i, s in doc.payee.ids if s],
                 T("ram:Name", doc.payee.name),
                 N("ram:SpecifiedLegalOrganization", None, None, N("ram:ID", doc.payee.legal_id, {"schemeID": doc.payee.legal_id_scheme})) if doc.payee.legal_id else None))
    for p in doc.payments:
        pm = N("ram:SpecifiedTradeSettlementPaymentMeans", None, None, T("ram:TypeCode", p.means_code), T("ram:Information", p.means_text))
        if p.card_id:
            pm.add(N("ram:ApplicableTradeSettlementFinancialCard", None, None, T("ram:ID", p.card_id), T("ram:CardholderName", p.card_holder)))
        if p.debited_iban:
            pm.add(N("ram:PayerPartyDebtorFinancialAccount", None, None, T("ram:IBANID", p.debited_iban)))
        for a in p.accounts:
            pm.add(N("ram:PayeePartyCreditorFinancialAccount", None, None, T("ram:IBANID", a.iban), T("ram:AccountName", a.name)))
            if a.bic:
                pm.add(N("ram:PayeeSpecifiedCreditorFinancialInstitution", None, None, T("ram:BICID", a.bic)))
        st.add(pm)
    for v in doc.vat:
        st.add(N("ram:ApplicableTradeTax", None, None, T("ram:CalculatedAmount", amt(v.tax)), T("ram:TypeCode", "VAT"), T("ram:ExemptionReason", v.reason),
                 T("ram:BasisAmount", amt(v.taxable)), T("ram:CategoryCode", v.category), T("ram:ExemptionReasonCode", v.reason_code),
                 T("ram:DueDateTypeCode", doc.tax_point_code), T("ram:RateApplicablePercent", pct_text(v.rate))))
    if doc.period_start or doc.period_end:
        st.add(N("ram:BillingSpecifiedPeriod", None, None, _c_date("ram:StartDateTime", doc.period_start), _c_date("ram:EndDateTime", doc.period_end)))
    for ac in doc.allowances + doc.charges:
        st.add(_c_ac(ac, True))
    mandate = next((p.mandate_id for p in doc.payments if p.mandate_id), "")
    if doc.payment_terms or doc.due_date or mandate:
        st.add(N("ram:SpecifiedTradePaymentTerms", None, None, T("ram:Description", doc.payment_terms), _c_date("ram:DueDateDateTime", doc.due_date), T("ram:DirectDebitMandateID", mandate)))
    t = doc.totals
    ms = N("ram:SpecifiedTradeSettlementHeaderMonetarySummation", None, None, T("ram:LineTotalAmount", amt(t.lines)),
           T("ram:ChargeTotalAmount", amt(t.charges)) if t.charges is not None else None, T("ram:AllowanceTotalAmount", amt(t.allowances)) if t.allowances is not None else None,
           T("ram:TaxBasisTotalAmount", amt(t.net)), N("ram:TaxTotalAmount", amt(t.vat), {"currencyID": cur}))
    if t.vat_acc is not None and doc.tax_currency:
        ms.add(N("ram:TaxTotalAmount", amt(t.vat_acc), {"currencyID": doc.tax_currency}))
    ms.add(T("ram:RoundingAmount", amt(t.rounding)) if t.rounding is not None else None, T("ram:GrandTotalAmount", amt(t.gross)),
           T("ram:TotalPrepaidAmount", amt(t.prepaid)) if t.prepaid is not None else None, T("ram:DuePayableAmount", amt(t.payable)))
    st.add(ms)
    for num, dt in doc.preceding:
        st.add(N("ram:InvoiceReferencedDocument", None, None, T("ram:IssuerAssignedID", num), _c_date("ram:FormattedIssueDateTime", dt, True)))
    if doc.buyer_accounting_ref:
        st.add(N("ram:ReceivableSpecifiedTradeAccountingAccount", None, None, T("ram:ID", doc.buyer_accounting_ref)))
    sc.add(st)
    root.add(sc)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + root.render()


def _c_line(ln: Line, doc: Invoice) -> N:
    n = N("ram:IncludedSupplyChainTradeLineItem")
    n.add(N("ram:AssociatedDocumentLineDocument", None, None, T("ram:LineID", ln.id), N("ram:IncludedNote", None, None, T("ram:Content", ln.note)) if ln.note else None))
    prod = N("ram:SpecifiedTradeProduct", None, None, N("ram:GlobalID", ln.std_id, {"schemeID": ln.std_scheme}) if ln.std_id else None,
             T("ram:SellerAssignedID", ln.seller_item_id), T("ram:BuyerAssignedID", ln.buyer_item_id), T("ram:Name", ln.name), T("ram:Description", ln.description))
    for name, val in ln.attributes:
        prod.add(N("ram:ApplicableProductCharacteristic", None, None, T("ram:Description", name), T("ram:Value", val)))
    if ln.class_code:
        prod.add(N("ram:DesignatedProductClassification", None, None, N("ram:ClassCode", ln.class_code, {"listID": ln.class_scheme})))
    if ln.origin_country:
        prod.add(N("ram:OriginTradeCountry", None, None, T("ram:ID", ln.origin_country)))
    n.add(prod)
    la = N("ram:SpecifiedLineTradeAgreement")
    if ln.order_line_ref:
        la.add(N("ram:BuyerOrderReferencedDocument", None, None, T("ram:LineID", ln.order_line_ref)))
    if ln.price_gross is not None:
        gp = N("ram:GrossPriceProductTradePrice", None, None, T("ram:ChargeAmount", price_text(ln.price_gross)))
        if ln.price_base_qty is not None:
            gp.add(N("ram:BasisQuantity", qty_text(ln.price_base_qty), {"unitCode": ln.price_base_unit or ln.unit}))
        if ln.price_discount is not None:
            gp.add(N("ram:AppliedTradeAllowanceCharge", None, None, N("ram:ChargeIndicator", None, None, T("udt:Indicator", "false")), T("ram:ActualAmount", price_text(ln.price_discount))))
        la.add(gp)
    npz = N("ram:NetPriceProductTradePrice", None, None, T("ram:ChargeAmount", price_text(ln.price)))
    if ln.price_base_qty is not None:
        npz.add(N("ram:BasisQuantity", qty_text(ln.price_base_qty), {"unitCode": ln.price_base_unit or ln.unit}))
    la.add(npz)
    n.add(la)
    n.add(N("ram:SpecifiedLineTradeDelivery", None, None, N("ram:BilledQuantity", qty_text(ln.quantity), {"unitCode": ln.unit})))
    ls = N("ram:SpecifiedLineTradeSettlement", None, None,
           N("ram:ApplicableTradeTax", None, None, T("ram:TypeCode", "VAT"), T("ram:CategoryCode", ln.vat_cat), T("ram:RateApplicablePercent", pct_text(ln.vat_rate))))
    if ln.period_start or ln.period_end:
        ls.add(N("ram:BillingSpecifiedPeriod", None, None, _c_date("ram:StartDateTime", ln.period_start), _c_date("ram:EndDateTime", ln.period_end)))
    for ac in ln.allowances + ln.charges:
        ls.add(_c_ac(ac, False))
    ls.add(N("ram:SpecifiedTradeSettlementLineMonetarySummation", None, None, T("ram:LineTotalAmount", amt(ln.net))))
    if ln.object_id:
        ls.add(N("ram:AdditionalReferencedDocument", None, None, T("ram:IssuerAssignedID", ln.object_id), T("ram:TypeCode", "130"), T("ram:ReferenceTypeCode", ln.object_scheme)))
    if ln.accounting_ref:
        ls.add(N("ram:ReceivableSpecifiedTradeAccountingAccount", None, None, T("ram:ID", ln.accounting_ref)))
    n.add(ls)
    return n
