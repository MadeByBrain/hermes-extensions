"""Code lists and small validators. Lists are written from public ISO/UN standards, kept lenient on purpose."""
from __future__ import annotations

import re

CURRENCIES = set("""AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BOV BRL BSD BTN BWP BYN BZD CAD CDF CHE CHF CHW
CLF CLP CNY COP COU CRC CUC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HRK HTG HUF IDR
ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK
MXN MXV MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SLL SOS SRD
SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD USN UYI UYU UYW UZS VED VES VND VUV WST XAF XAG XAU XBA XBB XBC XBD
XCD XDR XOF XPD XPF XPT XSU XTS XUA YER ZAR ZMW ZWL XXX""".split())

COUNTRIES = set("""AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG
CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP
GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS
LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH
PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM
TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW XI 1A""".split())

# UNTDID 1001 values accepted by EN 16931 (lenient union of the list and its usual extensions)
INVOICE_TYPES = set("""71 80 81 82 83 84 102 130 202 203 204 211 218 219 261 262 295 296 308 325 326 380 381 382 383 384 385 386 387 388 389 390
393 394 395 396 420 456 457 458 527 575 623 632 633 751 780 875 876 877 935""".split())
CREDIT_NOTE_TYPES = {"81", "83", "261", "262", "296", "308", "381", "396", "420", "458", "532"}
XRECHNUNG_TYPES = {"326", "380", "384", "389", "381", "875", "876", "877"}

VAT_CATEGORIES = ("S", "Z", "E", "AE", "K", "G", "O", "L", "M")
RULE_PREFIX = {"S": "BR-S", "Z": "BR-Z", "E": "BR-E", "AE": "BR-AE", "K": "BR-IC", "G": "BR-G", "O": "BR-O", "L": "BR-IG", "M": "BR-IP"}

# UN/ECE Recommendation 20 units that appear on most invoices (not the full list: unknown ones only warn)
UNITS = set("""C62 H87 HUR DAY MON ANN WEE MIN SEC KGM GRM TNE LTR MLT MTR CMT MMT KMT MTK MTQ KWH MWH WTT KWT LS XPP XBX XPK XRO XBG XCT XCS
XPA XPX XBE XCR XCX EA PR SET NPL NAR NMB D97 P1 PCE 1I 2P 4G 8Q ACR AMP BAR BHP BTU CEL CLT CMK CMQ CUR DAA DLT DMT DZN FAR FOT FTQ GLL
GLI GRO HLT HTZ INH INK INQ ISD JOU KEL KGS KJO KMH KMK KNT KPA KVA KVT KWN LBR LBS LPA LTN MBR MGM MHZ MIK MIL MLD MMK MMQ MPA MQH MQS
MSK MTS NEW NIU NTT OHM ONZ OZA OZI PAL PTD PTI PTL QAN QTD QTI QTL QTR RPM SAN SMI STI TNE TON VLT WEB WTT YDK YDQ YRD ZZ H88 H89""".split())

# VAT identifier shapes per country (plausibility only, never a verdict)
VAT_FORMATS = {
    "AT": r"ATU\d{8}", "BE": r"BE[01]\d{9}", "BG": r"BG\d{9,10}", "CY": r"CY\d{8}[A-Z]", "CZ": r"CZ\d{8,10}", "DE": r"DE\d{9}",
    "DK": r"DK\d{8}", "EE": r"EE\d{9}", "EL": r"EL\d{9}", "ES": r"ES[A-Z0-9]\d{7}[A-Z0-9]", "FI": r"FI\d{8}", "FR": r"FR[A-Z0-9]{2}\d{9}",
    "HR": r"HR\d{11}", "HU": r"HU\d{8}", "IE": r"IE(\d[A-Z0-9+*]\d{5}[A-Z]{1,2}|\d{7}[A-W][A-I]?)", "IT": r"IT\d{11}", "LT": r"LT(\d{9}|\d{12})",
    "LU": r"LU\d{8}", "LV": r"LV\d{11}", "MT": r"MT\d{8}", "NL": r"NL\d{9}B\d{2}", "PL": r"PL\d{10}", "PT": r"PT\d{9}", "RO": r"RO\d{2,10}",
    "SE": r"SE\d{12}", "SI": r"SI\d{8}", "SK": r"SK\d{10}", "XI": r"XI(\d{9}|\d{12}|GD\d{3}|HA\d{3})",
}


def iban_ok(value: str) -> bool:
    """Structure (two letters, two digits, 11 to 30 alphanumerics) and mod 97 checksum."""
    s = re.sub(r"\s+", "", value or "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s):
        return False
    moved = s[4:] + s[:4]
    digits = "".join(str(int(ch, 36)) for ch in moved)
    return int(digits) % 97 == 1


def vat_id_shape_ok(value: str) -> bool:
    s = re.sub(r"[\s.-]", "", value or "").upper()
    pat = VAT_FORMATS.get(s[:2])
    if pat is None:
        return True  # unknown country prefix: no opinion
    return re.fullmatch(pat, s) is not None
