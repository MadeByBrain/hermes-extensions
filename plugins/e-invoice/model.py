"""Common data model for EU e-invoices, named after the EN 16931 business terms (BT/BG)."""
from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, List, Optional, Tuple

CENT = Decimal("0.01")
XRECHNUNG_ID = "urn:cen.eu:en16931:2017#compliant#urn:xeinkauf.de:kosit:xrechnung_3.0"
EN16931_ID = "urn:cen.eu:en16931:2017"


def _unsigned_zero(value: Decimal) -> Decimal:
    """-0.00 becomes 0.00: tax on a base of -0.01 rounds to negative zero, and the official validator refuses that."""
    return value.copy_abs() if value.is_zero() else value


def q2(value: Decimal) -> Decimal:
    """Round half up to two decimals (money)."""
    return _unsigned_zero(value.quantize(CENT, rounding=ROUND_HALF_UP))


def to_decimal(text: Any) -> Optional[Decimal]:
    """Parse a plain decimal string. No exponent, no NaN, no thousands separator."""
    if text is None:
        return None
    s = str(text).strip()
    if not re.fullmatch(r"[+-]?\d+(\.\d+)?", s):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:  # pragma: no cover
        return None


def decimals_of(value: Optional[Decimal]) -> int:
    """Number of digits after the decimal point as written (trailing zeros count)."""
    if value is None:
        return 0
    exp = value.as_tuple().exponent
    return -exp if isinstance(exp, int) and exp < 0 else 0


def fmt_amount(value: Decimal, places: int = 2) -> str:
    return format(_unsigned_zero(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)), "f")


def fmt_plain(value: Decimal) -> str:
    """Decimal without exponent, trailing zeros removed (but never fewer than needed)."""
    s = format(_unsigned_zero(value), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def parse_iso_date(text: Any) -> Optional[str]:
    """Return YYYY-MM-DD for a valid ISO date or YYYYMMDD, else None."""
    if text is None:
        return None
    s = str(text).strip()
    m = re.fullmatch(r"(\d{4})-?(\d{2})-?(\d{2})", s)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return None


@dataclass
class Address:
    street: str = ""
    street2: str = ""
    street3: str = ""
    city: str = ""
    postcode: str = ""
    subdivision: str = ""
    country: str = ""

    def present(self) -> bool:
        return any(dataclasses.astuple(self))


@dataclass
class Contact:
    name: str = ""
    phone: str = ""
    email: str = ""

    def present(self) -> bool:
        return any(dataclasses.astuple(self))


@dataclass
class Party:
    present: bool = False
    name: str = ""
    trading_name: str = ""
    ids: List[Tuple[str, str]] = field(default_factory=list)  # (id, scheme)
    legal_id: str = ""
    legal_id_scheme: str = ""
    legal_info: str = ""
    vat_id: str = ""
    tax_id: str = ""
    endpoint: str = ""
    endpoint_scheme: str = ""
    address: Address = field(default_factory=Address)
    contact: Contact = field(default_factory=Contact)


@dataclass
class Delivery:
    present: bool = False
    name: str = ""
    location_id: str = ""
    location_scheme: str = ""
    date: str = ""
    address: Address = field(default_factory=Address)


@dataclass
class AllowanceCharge:
    is_charge: bool = False
    amount: Optional[Decimal] = None
    base: Optional[Decimal] = None
    percent: Optional[Decimal] = None
    reason: str = ""
    reason_code: str = ""
    vat_cat: str = ""
    vat_rate: Optional[Decimal] = None


@dataclass
class PayAccount:
    iban: str = ""
    name: str = ""
    bic: str = ""


@dataclass
class Payment:
    means_code: str = ""
    means_text: str = ""
    remittance: str = ""
    accounts: List[PayAccount] = field(default_factory=list)
    card_id: str = ""
    card_holder: str = ""
    mandate_id: str = ""
    debited_iban: str = ""


@dataclass
class Attachment:
    ref_id: str = ""
    description: str = ""
    uri: str = ""
    mime: str = ""
    filename: str = ""
    has_data: bool = False
    type_code: str = ""


@dataclass
class VatBreak:
    category: str = ""
    rate: Optional[Decimal] = None
    taxable: Optional[Decimal] = None
    tax: Optional[Decimal] = None
    reason: str = ""
    reason_code: str = ""


@dataclass
class Totals:
    lines: Optional[Decimal] = None
    allowances: Optional[Decimal] = None
    charges: Optional[Decimal] = None
    net: Optional[Decimal] = None
    vat: Optional[Decimal] = None
    vat_acc: Optional[Decimal] = None
    gross: Optional[Decimal] = None
    prepaid: Optional[Decimal] = None
    rounding: Optional[Decimal] = None
    payable: Optional[Decimal] = None


@dataclass
class Line:
    id: str = ""
    note: str = ""
    object_id: str = ""
    object_scheme: str = ""
    quantity: Optional[Decimal] = None
    unit: str = ""
    net: Optional[Decimal] = None
    order_line_ref: str = ""
    accounting_ref: str = ""
    period_start: str = ""
    period_end: str = ""
    allowances: List[AllowanceCharge] = field(default_factory=list)
    charges: List[AllowanceCharge] = field(default_factory=list)
    price: Optional[Decimal] = None
    price_discount: Optional[Decimal] = None
    price_gross: Optional[Decimal] = None
    price_base_qty: Optional[Decimal] = None
    price_base_unit: str = ""
    vat_cat: str = ""
    vat_rate: Optional[Decimal] = None
    name: str = ""
    description: str = ""
    seller_item_id: str = ""
    buyer_item_id: str = ""
    std_id: str = ""
    std_scheme: str = ""
    class_code: str = ""
    class_scheme: str = ""
    origin_country: str = ""
    attributes: List[Tuple[str, str]] = field(default_factory=list)


@dataclass
class Invoice:
    syntax: str = ""            # "ubl" or "cii"
    kind: str = ""              # "Invoice" or "CreditNote"
    customization: str = ""
    profile_id: str = ""
    number: str = ""
    issue_date: str = ""
    due_date: str = ""
    type_code: str = ""
    notes: List[str] = field(default_factory=list)
    tax_point_date: str = ""
    tax_point_code: str = ""
    currency: str = ""
    tax_currency: str = ""
    buyer_accounting_ref: str = ""
    buyer_reference: str = ""
    period_start: str = ""
    period_end: str = ""
    order_ref: str = ""
    sales_order_ref: str = ""
    preceding: List[Tuple[str, str]] = field(default_factory=list)
    despatch_ref: str = ""
    receiving_ref: str = ""
    tender_ref: str = ""
    contract_ref: str = ""
    project_ref: str = ""
    invoiced_object: str = ""
    attachments: List[Attachment] = field(default_factory=list)
    seller: Party = field(default_factory=Party)
    buyer: Party = field(default_factory=Party)
    payee: Party = field(default_factory=Party)
    tax_rep: Party = field(default_factory=Party)
    delivery: Delivery = field(default_factory=Delivery)
    payments: List[Payment] = field(default_factory=list)
    creditor_id: str = ""
    payment_terms: str = ""
    allowances: List[AllowanceCharge] = field(default_factory=list)
    charges: List[AllowanceCharge] = field(default_factory=list)
    vat: List[VatBreak] = field(default_factory=list)
    totals: Totals = field(default_factory=Totals)
    lines: List[Line] = field(default_factory=list)
    issues: List[Tuple[str, str]] = field(default_factory=list)  # (code, text) found while reading
    cii_profile: str = ""

    def is_xrechnung(self) -> bool:
        return self.customization.startswith(XRECHNUNG_ID)

    def to_dict(self) -> dict:
        d = _conv(self)
        d.pop("issues", None)
        return _clean(d)


def _conv(x: Any) -> Any:
    if isinstance(x, Decimal):
        return format(x, "f")
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return {f.name: _conv(getattr(x, f.name)) for f in dataclasses.fields(x)}
    if isinstance(x, (list, tuple)):
        return [_conv(v) for v in x]
    return x


def _clean(x: Any) -> Any:
    """Drop empty values to keep tool answers short."""
    if isinstance(x, dict):
        d = {k: _clean(v) for k, v in x.items()}
        return {k: v for k, v in d.items() if v not in ("", None, [], {}, False)}
    if isinstance(x, list):
        return [_clean(i) for i in x]
    return x
