"""User-facing texts (English and German). Rule IDs follow the public EN 16931 and XRechnung naming;
the sentences are our own wording."""
from __future__ import annotations

from typing import Dict, Tuple

# business term -> (English name, German name)
BT: Dict[str, Tuple[str, str]] = {
    "BT-1": ("Invoice number", "Rechnungsnummer"), "BT-2": ("Issue date", "Rechnungsdatum"),
    "BT-3": ("Invoice type code", "Rechnungstyp"), "BT-5": ("Invoice currency", "Rechnungswährung"),
    "BT-6": ("VAT accounting currency", "Steuerwährung"), "BT-7": ("Tax point date", "Steuerdatum"),
    "BT-8": ("Tax point date code", "Code Steuerdatum"), "BT-9": ("Due date", "Fälligkeitsdatum"),
    "BT-10": ("Buyer reference (Leitweg-ID)", "Käuferreferenz (Leitweg-ID)"), "BT-20": ("Payment terms", "Zahlungsbedingungen"),
    "BT-23": ("Business process", "Geschäftsprozess"), "BT-24": ("Specification identifier", "Spezifikationskennung"),
    "BT-25": ("Preceding invoice number", "Nummer der Vorrechnung"), "BT-26": ("Preceding invoice date", "Datum der Vorrechnung"),
    "BT-27": ("Seller name", "Name des Verkäufers"), "BT-29": ("Seller identifier", "Kennung des Verkäufers"),
    "BT-30": ("Seller legal registration identifier", "Handelsregisterkennung des Verkäufers"),
    "BT-31": ("Seller VAT identifier", "USt-IdNr. des Verkäufers"), "BT-32": ("Seller tax number", "Steuernummer des Verkäufers"),
    "BT-34": ("Seller electronic address", "Elektronische Adresse des Verkäufers"),
    "BT-37": ("Seller city", "Ort des Verkäufers"), "BT-38": ("Seller post code", "PLZ des Verkäufers"),
    "BT-40": ("Seller country code", "Land des Verkäufers"), "BT-41": ("Seller contact name", "Ansprechpartner des Verkäufers"),
    "BT-42": ("Seller contact phone", "Telefon des Ansprechpartners"), "BT-43": ("Seller contact email", "E-Mail des Ansprechpartners"),
    "BT-44": ("Buyer name", "Name des Käufers"), "BT-48": ("Buyer VAT identifier", "USt-IdNr. des Käufers"),
    "BT-49": ("Buyer electronic address", "Elektronische Adresse des Käufers"),
    "BT-52": ("Buyer city", "Ort des Käufers"), "BT-53": ("Buyer post code", "PLZ des Käufers"),
    "BT-55": ("Buyer country code", "Land des Käufers"), "BT-59": ("Payee name", "Name des Zahlungsempfängers"),
    "BT-62": ("Tax representative name", "Name des Steuervertreters"), "BT-63": ("Tax representative VAT identifier", "USt-IdNr. des Steuervertreters"),
    "BT-66": ("Tax representative city", "Ort des Steuervertreters"), "BT-69": ("Tax representative country code", "Land des Steuervertreters"),
    "BT-72": ("Actual delivery date", "Lieferdatum"), "BT-77": ("Delivery city", "Lieferort"),
    "BT-78": ("Delivery post code", "PLZ des Lieferorts"), "BT-80": ("Delivery country code", "Land des Lieferorts"),
    "BT-81": ("Payment means code", "Zahlungsart"), "BT-84": ("Payment account identifier (IBAN)", "Zahlungskonto (IBAN)"),
    "BT-87": ("Payment card number", "Kartennummer"), "BT-89": ("Direct debit mandate reference", "Mandatsreferenz"), "BT-90": ("Creditor identifier", "Gläubiger-Identifikationsnummer"),
    "BT-91": ("Debited account (IBAN)", "Belastetes Konto (IBAN)"),
    "BT-92": ("Document allowance amount", "Betrag des Nachlasses"), "BT-95": ("Document allowance VAT category", "Steuerkategorie des Nachlasses"),
    "BT-97": ("Document allowance reason", "Grund des Nachlasses"), "BT-99": ("Document charge amount", "Betrag des Zuschlags"),
    "BT-102": ("Document charge VAT category", "Steuerkategorie des Zuschlags"), "BT-104": ("Document charge reason", "Grund des Zuschlags"),
    "BT-106": ("Sum of line net amounts", "Summe der Positionsnettobeträge"), "BT-107": ("Sum of document allowances", "Summe der Nachlässe"),
    "BT-108": ("Sum of document charges", "Summe der Zuschläge"), "BT-109": ("Total without VAT", "Gesamtbetrag ohne USt"),
    "BT-110": ("Total VAT amount", "Gesamtbetrag der USt"), "BT-111": ("Total VAT in accounting currency", "USt-Betrag in Steuerwährung"),
    "BT-112": ("Total with VAT", "Gesamtbetrag mit USt"), "BT-113": ("Prepaid amount", "Vorausgezahlter Betrag"),
    "BT-114": ("Rounding amount", "Rundungsbetrag"), "BT-115": ("Amount due for payment", "Zahlbetrag"),
    "BT-116": ("VAT category taxable amount", "Steuerbemessungsgrundlage"), "BT-117": ("VAT category tax amount", "Steuerbetrag der Kategorie"),
    "BT-118": ("VAT category code", "Steuerkategorie"), "BT-119": ("VAT category rate", "Steuersatz"),
    "BT-120": ("VAT exemption reason", "Befreiungsgrund"), "BT-122": ("Supporting document reference", "Kennung der Anlage"),
    "BT-126": ("Line identifier", "Positionsnummer"), "BT-129": ("Invoiced quantity", "Menge"),
    "BT-130": ("Unit of measure", "Mengeneinheit"), "BT-131": ("Line net amount", "Positionsnettobetrag"),
    "BT-134": ("Line period start", "Beginn des Leistungszeitraums der Position"),
    "BT-135": ("Line period end", "Ende des Leistungszeitraums der Position"),
    "BT-136": ("Line allowance amount", "Betrag des Positionsnachlasses"), "BT-139": ("Line allowance reason", "Grund des Positionsnachlasses"),
    "BT-141": ("Line charge amount", "Betrag des Positionszuschlags"), "BT-144": ("Line charge reason", "Grund des Positionszuschlags"),
    "BT-146": ("Item net price", "Nettopreis"), "BT-148": ("Item gross price", "Bruttopreis"),
    "BT-151": ("Line VAT category", "Steuerkategorie der Position"), "BT-152": ("Line VAT rate", "Steuersatz der Position"),
    "BT-153": ("Item name", "Artikelname"), "BT-157": ("Item standard identifier", "Standardkennung des Artikels"),
    "BT-158": ("Item classification identifier", "Klassifikationskennung des Artikels"),
    "BT-73": ("Invoicing period start", "Beginn des Abrechnungszeitraums"), "BT-74": ("Invoicing period end", "Ende des Abrechnungszeitraums"),
    "BG-3": ("Preceding invoice reference", "Vorrechnung"), "BG-6": ("Seller contact", "Ansprechpartner des Verkäufers"),
    "BG-16": ("Payment instructions", "Zahlungsanweisungen"), "BG-23": ("VAT breakdown", "Steueraufschlüsselung"),
    "BG-25": ("Invoice line", "Rechnungsposition"),
}


def bt_name(bt: str, lang: str) -> str:
    pair = BT.get(bt)
    if not pair:
        return bt
    return pair[1] if lang == "de" else pair[0]


# rules that only say "this mandatory field is missing"  rule -> BT
REQUIRED = {
    "BR-01": "BT-24", "BR-02": "BT-1", "BR-03": "BT-2", "BR-04": "BT-3", "BR-05": "BT-5", "BR-06": "BT-27", "BR-07": "BT-44",
    "BR-09": "BT-40", "BR-11": "BT-55", "BR-12": "BT-106", "BR-13": "BT-109", "BR-14": "BT-112", "BR-15": "BT-115",
    "BR-17": "BT-59", "BR-18": "BT-62", "BR-20": "BT-69", "BR-21": "BT-126", "BR-22": "BT-129", "BR-23": "BT-130",
    "BR-24": "BT-131", "BR-25": "BT-153", "BR-26": "BT-146", "BR-32": "BT-95", "BR-33": "BT-97", "BR-31": "BT-92",
    "BR-36": "BT-99", "BR-37": "BT-102", "BR-38": "BT-104", "BR-41": "BT-136", "BR-42": "BT-139", "BR-43": "BT-141",
    "BR-44": "BT-144", "BR-45": "BT-116", "BR-46": "BT-117", "BR-47": "BT-118", "BR-48": "BT-119", "BR-49": "BT-81",
    "BR-50": "BT-84", "BR-51": "BT-87", "BR-52": "BT-122", "BR-53": "BT-111", "BR-55": "BT-25", "BR-56": "BT-63",
    "BR-57": "BT-80", "BR-61": "BT-84", "BR-62": "BT-34", "BR-63": "BT-49", "BR-CO-04": "BT-151",
    "BR-DE-3": "BT-37", "BR-DE-4": "BT-38", "BR-DE-5": "BT-41", "BR-DE-6": "BT-42", "BR-DE-7": "BT-43", "BR-DE-8": "BT-52",
    "BR-DE-9": "BT-53", "BR-DE-10": "BT-77", "BR-DE-11": "BT-78", "BR-DE-14": "BT-119", "BR-DE-15": "BT-10",
}

# every other rule: (English, German). {x} placeholders are filled by the check.
MSG: Dict[str, Tuple[str, str]] = {
    "BR-08": ("The seller has no postal address.", "Der Verkäufer hat keine Postanschrift."),
    "BR-10": ("The buyer has no postal address.", "Der Käufer hat keine Postanschrift."),
    "BR-16": ("The invoice has no invoice line.", "Die Rechnung enthält keine Rechnungsposition."),
    "BR-19": ("The tax representative has no postal address.", "Der Steuervertreter hat keine Postanschrift."),
    "BR-27": ("Line {line}: the item net price is negative.", "Position {line}: Der Nettopreis ist negativ."),
    "BR-28": ("Line {line}: the item gross price is negative.", "Position {line}: Der Bruttopreis ist negativ."),
    "BR-29": ("The invoicing period ends before it starts.", "Der Abrechnungszeitraum endet vor seinem Beginn."),
    "BR-30": ("Line {line}: the line period ends before it starts.", "Position {line}: Der Leistungszeitraum endet vor seinem Beginn."),
    "BR-54": ("Line {line}: an item attribute needs both a name and a value.", "Position {line}: Ein Artikelmerkmal braucht Name und Wert."),
    "BR-64": ("Line {line}: the item standard identifier needs a scheme identifier.", "Position {line}: Die Standardkennung braucht eine Schemakennung."),
    "BR-65": ("Line {line}: the item classification identifier needs a scheme identifier.", "Position {line}: Die Klassifikationskennung braucht eine Schemakennung."),
    "BR-CO-03": ("Tax point date (BT-7) and tax point date code (BT-8) must not both be given.", "Steuerdatum (BT-7) und Code (BT-8) dürfen nicht zusammen angegeben werden."),
    "BR-CO-09": ("The VAT identifier {value} must start with a two letter country code (EL for Greece).", "Die USt-IdNr. {value} muss mit einem zweistelligen Ländercode beginnen (EL für Griechenland)."),
    "BR-CO-10": ("Sum of line net amounts (BT-106) is {have}, the lines add up to {want}.", "Die Summe der Positionsnettobeträge (BT-106) ist {have}, die Positionen ergeben {want}."),
    "BR-CO-11": ("Sum of document allowances (BT-107) is {have}, the allowances add up to {want}.", "Die Summe der Nachlässe (BT-107) ist {have}, die Nachlässe ergeben {want}."),
    "BR-CO-12": ("Sum of document charges (BT-108) is {have}, the charges add up to {want}.", "Die Summe der Zuschläge (BT-108) ist {have}, die Zuschläge ergeben {want}."),
    "BR-CO-13": ("Total without VAT (BT-109) is {have}, but lines minus allowances plus charges is {want}.", "Der Gesamtbetrag ohne USt (BT-109) ist {have}, Positionen minus Nachlässe plus Zuschläge ergeben {want}."),
    "BR-CO-14": ("Total VAT (BT-110) is {have}, the VAT breakdown adds up to {want}.", "Die Gesamt-USt (BT-110) ist {have}, die Aufschlüsselung ergibt {want}."),
    "BR-CO-15": ("Total with VAT (BT-112) is {have}, but total without VAT plus VAT is {want}.", "Der Gesamtbetrag mit USt (BT-112) ist {have}, Netto plus USt ergibt {want}."),
    "BR-CO-16": ("Amount due (BT-115) is {have}, but total with VAT minus prepaid plus rounding is {want}.", "Der Zahlbetrag (BT-115) ist {have}, Brutto minus Vorauszahlung plus Rundung ergibt {want}."),
    "BR-CO-17": ("VAT category {cat} {rate} %: tax amount is {have}, taxable amount times rate gives {want}.", "Steuerkategorie {cat} {rate} %: Der Steuerbetrag ist {have}, Bemessungsgrundlage mal Satz ergibt {want}."),
    "BR-CO-18": ("The invoice has no VAT breakdown.", "Die Rechnung enthält keine Steueraufschlüsselung."),
    "BR-CO-21": ("A document allowance needs a reason or a reason code.", "Ein Nachlass braucht einen Grund oder einen Grundcode."),
    "BR-CO-22": ("A document charge needs a reason or a reason code.", "Ein Zuschlag braucht einen Grund oder einen Grundcode."),
    "BR-CO-23": ("Line {line}: a line allowance needs a reason or a reason code.", "Position {line}: Ein Positionsnachlass braucht einen Grund oder Grundcode."),
    "BR-CO-24": ("Line {line}: a line charge needs a reason or a reason code.", "Position {line}: Ein Positionszuschlag braucht einen Grund oder Grundcode."),
    "BR-CO-25": ("The amount due is positive, so a due date (BT-9) or payment terms (BT-20) is needed.", "Der Zahlbetrag ist positiv, daher sind Fälligkeitsdatum (BT-9) oder Zahlungsbedingungen (BT-20) nötig."),
    "BR-CO-26": ("The seller needs an identifier (BT-29), a legal registration identifier (BT-30) or a VAT identifier (BT-31).", "Der Verkäufer braucht eine Kennung (BT-29), eine Registerkennung (BT-30) oder eine USt-IdNr. (BT-31)."),
    "BR-CL-01": ("Invoice type code {value} is not in the code list.", "Der Rechnungstyp {value} steht nicht in der Codeliste."),
    "BR-CL-04": ("Currency code {value} is not a known ISO 4217 code.", "Der Währungscode {value} ist kein bekannter ISO-4217-Code."),
    "BR-CL-05": ("VAT accounting currency {value} is not a known ISO 4217 code.", "Die Steuerwährung {value} ist kein bekannter ISO-4217-Code."),
    "BR-CL-14": ("Country code {value} is not a known ISO 3166 code.", "Der Ländercode {value} ist kein bekannter ISO-3166-Code."),
    "BR-CL-16": ("Payment means code {value} is not in the code list.", "Die Zahlungsart {value} steht nicht in der Codeliste."),
    "BR-CL-17": ("VAT category code {value} is not in the code list (S, Z, E, AE, K, G, O, L, M).", "Der Steuerkategorie-Code {value} steht nicht in der Codeliste (S, Z, E, AE, K, G, O, L, M)."),
    "BR-CL-23": ("Line {line}: unit code {value} is not in the list of common units. Check it.", "Position {line}: Der Einheitencode {value} gehört nicht zu den häufigen Einheiten. Bitte prüfen."),
    "BR-DE-1": ("XRechnung needs payment instructions (BG-16).", "Die XRechnung braucht Zahlungsanweisungen (BG-16)."),
    "BR-DE-2": ("XRechnung needs a seller contact (BG-6).", "Die XRechnung braucht einen Ansprechpartner des Verkäufers (BG-6)."),
    "BR-DE-13": ("Payment instructions need a credit transfer account, a payment card or a direct debit, matching the payment means code.", "Die Zahlungsanweisung braucht Konto, Karte oder Lastschrift passend zur Zahlungsart."),
    "BR-DE-16": ("Line, allowance or charge with VAT category {cat} needs the seller VAT identifier, seller tax number or tax representative VAT identifier.", "Position, Nachlass oder Zuschlag mit Steuerkategorie {cat} braucht USt-IdNr., Steuernummer des Verkäufers oder USt-IdNr. des Steuervertreters."),
    "BR-DE-17": ("Invoice type code {value} is not allowed in XRechnung (allowed: 326, 380, 381, 384, 389, 875, 876, 877).", "Der Rechnungstyp {value} ist in der XRechnung nicht erlaubt (erlaubt: 326, 380, 381, 384, 389, 875, 876, 877)."),
    "BR-DE-18": ("A structured cash discount line in the payment terms is malformed: {value}", "Eine strukturierte Skonto-Zeile in den Zahlungsbedingungen ist fehlerhaft: {value}"),
    "BR-DE-19": ("The IBAN {value} for payment means 58 is not valid (checksum or format).", "Die IBAN {value} bei Zahlungsart 58 ist ungültig (Prüfziffer oder Format)."),
    "BR-DE-20": ("The IBAN {value} of the debited account is not valid (checksum or format).", "Die IBAN {value} des belasteten Kontos ist ungültig (Prüfziffer oder Format)."),
    "BR-DE-21": ("The specification identifier is not the XRechnung 3.0 identifier.", "Die Spezifikationskennung ist nicht die der XRechnung 3.0."),
    "BR-DE-22": ("Attachment file names must be unique: {value}", "Dateinamen von Anlagen müssen eindeutig sein: {value}"),
    "BR-DE-23": ("Payment means {value} is a credit transfer: it needs an account (BG-17) and no card or mandate.", "Zahlungsart {value} ist eine Überweisung: Sie braucht ein Konto (BG-17), aber keine Karte und kein Mandat."),
    "BR-DE-24": ("Payment means {value} is a card payment: it needs card data (BG-18) and no account or mandate.", "Zahlungsart {value} ist eine Kartenzahlung: Sie braucht Kartendaten (BG-18), aber kein Konto und kein Mandat."),
    "BR-DE-25": ("Payment means {value} is a direct debit: it needs mandate data (BG-19) and no account or card.", "Zahlungsart {value} ist eine Lastschrift: Sie braucht Mandatsdaten (BG-19), aber kein Konto und keine Karte."),
    "BR-DE-26": ("A corrected invoice (type 384) needs a reference to the preceding invoice (BG-3).", "Eine Korrekturrechnung (Typ 384) braucht die Referenz auf die Vorrechnung (BG-3)."),
    "BR-DE-27": ("The seller contact phone number needs at least three digits.", "Die Telefonnummer des Ansprechpartners braucht mindestens drei Ziffern."),
    "BR-DE-28": ("The seller contact email address is not a valid address.", "Die E-Mail-Adresse des Ansprechpartners ist keine gültige Adresse."),
    "BR-DE-30": ("A direct debit needs the creditor identifier of the seller (BT-90).", "Eine Lastschrift braucht die Gläubiger-Identifikationsnummer des Verkäufers (BT-90)."),
    "BR-DE-31": ("A direct debit needs the debited account (BT-91).", "Eine Lastschrift braucht das belastete Konto (BT-91)."),
    "PEPPOL-EN16931-R001": ("The business process (BT-23) is missing. The XRechnung validator configuration also applies this Peppol rule.", "Der Geschäftsprozess (BT-23) fehlt. Die Prüfkonfiguration der XRechnung wendet diese Peppol-Regel ebenfalls an."),
    "FMT-NUMBER": ("{value}", "{value}"),
    "FMT-DATE": ("{value}", "{value}"),
    "PL-IBAN": ("The IBAN {value} does not pass the checksum test.", "Die IBAN {value} besteht die Prüfziffernprüfung nicht."),
    "PL-VATID": ("The VAT identifier {value} does not match the usual format of its country.", "Die USt-IdNr. {value} passt nicht zum üblichen Format ihres Landes."),
    "PL-DUE": ("The due date {value} is before the issue date.", "Das Fälligkeitsdatum {value} liegt vor dem Rechnungsdatum."),
    "PL-DELIVERY": ("No delivery or service date is given (BT-72, invoicing period or line period). German VAT law normally asks for one.", "Es ist kein Liefer- oder Leistungsdatum angegeben (BT-72, Abrechnungszeitraum oder Positionszeitraum). Das deutsche Umsatzsteuerrecht verlangt es in der Regel."),
    "PL-LINE": ("Line {line}: net amount {have} differs from quantity times price ({want}).", "Position {line}: Der Nettobetrag {have} weicht von Menge mal Preis ab ({want})."),
    "PL-PROFILE": ("This ZUGFeRD/Factur-X profile ({value}) has no invoice lines. Only the totals can be checked.", "Dieses ZUGFeRD-/Factur-X-Profil ({value}) enthält keine Rechnungspositionen. Es können nur die Summen geprüft werden."),
    "PL-CURRENCY": ("{value}", "{value}"),
}

# auto-built messages for the DEC rules
DEC_MSG = ("{name} ({bt}) has more than two decimal places: {value}.", "{name} ({bt}) hat mehr als zwei Nachkommastellen: {value}.")


def render(rule: str, lang: str, bt: str = "", **kw) -> str:
    kw = {k: (format(v, "f") if hasattr(v, "as_tuple") else v) for k, v in kw.items()}
    if rule in REQUIRED:
        name = bt_name(REQUIRED[rule], lang)
        tail = kw.get("line")
        base = ("Mandatory field missing: %s (%s)" % (name, REQUIRED[rule])) if lang != "de" else ("Pflichtangabe fehlt: %s (%s)" % (name, REQUIRED[rule]))
        if tail:
            base += (" in line %s" % tail) if lang != "de" else (" in Position %s" % tail)
        return base + "."
    if rule.startswith("BR-DEC-"):
        pair = DEC_MSG
        return pair[1 if lang == "de" else 0].format(name=bt_name(bt, lang), bt=bt, **kw)
    if rule in MSG:
        pair = MSG[rule]
        try:
            return pair[1 if lang == "de" else 0].format(**kw)
        except (KeyError, IndexError):
            return pair[1 if lang == "de" else 0]
    # VAT category rules: BR-S-*, BR-Z-* ... built from a generic text
    return ("Rule %s is violated. %s" % (rule, kw.get("detail", ""))).strip() if lang != "de" else ("Regel %s ist verletzt. %s" % (rule, kw.get("detail", ""))).strip()
