"""Generate SYNTHETIC invoice samples and their expected answers.

Run from the repo root:  python samples/generate_samples.py

Every vendor, address, tax ID and invoice number here is fictional. The PDFs
are rendered with the standard Helvetica font using only the standard library,
so no extra dependency is needed. Output is deterministic: rerunning the script
rewrites identical files.

"poor" scan quality is simulated by skewing the page slightly and using it on
a few files. It is an approximation, not a real scan.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Locale:
    language: str  # ISO 639-1
    locale: str  # BCP 47 style tag, stored in the expected JSON
    style: str  # "us" 1,234.56 | "eu" 1.234,56 | "fr" 1 234,56
    date_format: str  # strftime pattern printed on the page
    currency: str  # ISO 4217
    symbol: str
    tax_label: str
    labels: dict[str, str]


@dataclass(frozen=True)
class Line:
    description: str
    quantity: str
    unit_price: str


@dataclass(frozen=True)
class Spec:
    locale: Locale
    vendor: str
    address: str
    tax_id: str
    number: str
    invoice_date: date
    lines: tuple[Line, ...]
    tax_rate: str  # percent
    freight: str
    handling: str
    incoterms: str | None
    poor_scan: bool = False


def _labels(**kw: str) -> dict[str, str]:
    return kw


EN_US = Locale(
    "en", "en-US", "us", "%m/%d/%Y", "USD", "$", "Sales tax",
    _labels(title="INVOICE", number="Invoice #", date="Date", supplier="From",
            description="Description", qty="Qty", unit="Unit price", amount="Amount",
            subtotal="Subtotal", freight="Freight", handling="Handling", total="Total due"),
)
EN_GB = Locale(
    "en", "en-GB", "us", "%d/%m/%Y", "GBP", "£", "VAT",
    _labels(title="INVOICE", number="Invoice no.", date="Date", supplier="From",
            description="Description", qty="Qty", unit="Unit price", amount="Amount",
            subtotal="Subtotal", freight="Carriage", handling="Handling", total="Total"),
)
EN_AU = Locale(
    "en", "en-AU", "us", "%d/%m/%Y", "AUD", "$", "GST",
    _labels(title="TAX INVOICE", number="Invoice number", date="Date", supplier="Supplier",
            description="Description", qty="Qty", unit="Unit price", amount="Amount",
            subtotal="Subtotal", freight="Freight", handling="Handling", total="Total"),
)
DE = Locale(
    "de", "de-DE", "eu", "%d.%m.%Y", "EUR", "€", "MwSt.",
    _labels(title="Rechnung", number="Rechnungsnr.", date="Datum", supplier="Lieferant",
            description="Beschreibung", qty="Menge", unit="Einzelpreis", amount="Betrag",
            subtotal="Zwischensumme", freight="Fracht", handling="Bearbeitung", total="Gesamtbetrag"),
)
FR = Locale(
    "fr", "fr-FR", "fr", "%d/%m/%Y", "EUR", "€", "TVA",
    _labels(title="Facture", number="N° de facture", date="Date", supplier="Fournisseur",
            description="Désignation", qty="Qté", unit="Prix unitaire", amount="Montant",
            subtotal="Sous-total HT", freight="Transport", handling="Manutention", total="Total TTC"),
)
ES = Locale(
    "es", "es-ES", "eu", "%d/%m/%Y", "EUR", "€", "IVA",
    _labels(title="Factura", number="Nº factura", date="Fecha", supplier="Proveedor",
            description="Descripción", qty="Cant.", unit="Precio unitario", amount="Importe",
            subtotal="Base imponible", freight="Transporte", handling="Manipulación", total="Total"),
)
IT = Locale(
    "it", "it-IT", "eu", "%d/%m/%Y", "EUR", "€", "IVA",
    _labels(title="Fattura", number="N. fattura", date="Data", supplier="Fornitore",
            description="Descrizione", qty="Qtà", unit="Prezzo unit.", amount="Importo",
            subtotal="Imponibile", freight="Trasporto", handling="Gestione", total="Totale"),
)
PT = Locale(
    "pt", "pt-PT", "eu", "%d-%m-%Y", "EUR", "€", "IVA",
    _labels(title="Fatura", number="N.º da fatura", date="Data", supplier="Fornecedor",
            description="Descrição", qty="Qtd.", unit="Preço unit.", amount="Montante",
            subtotal="Subtotal", freight="Transporte", handling="Manuseamento", total="Total"),
)
NL = Locale(
    "nl", "nl-NL", "eu", "%d-%m-%Y", "EUR", "€", "BTW",
    _labels(title="Factuur", number="Factuurnummer", date="Datum", supplier="Leverancier",
            description="Omschrijving", qty="Aantal", unit="Stukprijs", amount="Bedrag",
            subtotal="Subtotaal", freight="Vracht", handling="Behandeling", total="Totaal"),
)


def L(desc: str, qty: str, unit: str) -> Line:
    return Line(desc, qty, unit)


SPECS: list[Spec] = [
    # English (US, GB, AU)
    Spec(EN_US, "Ferrum Industrial Supply Co.", "1450 Harbor Way, Tacoma, WA 98402", "EIN 91-2834517",
         "US-20417", date(2026, 2, 3),
         (L("Steel hex bolts M10 (box of 100)", "4", "38.50"), L("Cutting disc 230 mm", "12", "6.75")),
         "8.25", "45.00", "12.50", None),
    Spec(EN_US, "Cascade Paper & Print LLC", "88 Mill Road, Portland, OR 97209", "EIN 84-5510293",
         "CP-7782", date(2026, 3, 14),
         (L("Copy paper A4 (case)", "10", "42.00"), L("Toner cartridge black", "3", "119.99")),
         "8.25", "0.00", "0.00", None),
    Spec(EN_US, "Brightline Medical Supply Inc.", "2200 Westgate Blvd, Austin, TX 78746", "EIN 62-0018837",
         "BM-30591", date(2026, 4, 2),
         (L("Nitrile gloves L (box)", "25", "11.20"), L("Surgical masks (case)", "6", "58.00")),
         "6.25", "85.00", "9.90", "FOB", poor_scan=True),
    Spec(EN_GB, "Thames Valley Fasteners Ltd", "Unit 4, Brindley Estate, Reading RG2 0QA", "GB 224 7716 83",
         "TVF-55102", date(2026, 1, 19),
         (L("Stainless washers M8 (pack 500)", "6", "14.25"), L("Anchor bolts 12x100", "40", "1.85")),
         "20", "32.00", "0.00", "DAP"),
    Spec(EN_GB, "Northgate Print Works Ltd", "7 Canal Street, Leeds LS1 4DT", "GB 118 4420 09",
         "NPW-2231", date(2026, 2, 27),
         (L("Business cards (500)", "2", "38.00"), L("Banner 2x1 m vinyl", "1", "64.50")),
         "20", "0.00", "7.50", None),
    Spec(EN_GB, "Clyde Coastal Packaging Ltd", "Scott Lane 19, Glasgow G1 2JY", "GB 306 1182 47",
         "CCP-9018", date(2026, 3, 30),
         (L("Corrugated boxes 40x30x20", "200", "0.95"), L("Pallet wrap roll 500 mm", "8", "4.40")),
         "20", "58.00", "0.00", "EXW"),
    Spec(EN_AU, "Brisbane Coastal Parts Pty Ltd", "14 Wharf St, Brisbane QLD 4000", "ABN 51 824 753 556",
         "BCP-4471", date(2026, 2, 11),
         (L("Marine bearing 40 mm", "5", "27.80"), L("Grease cartridge 400 g", "24", "5.10")),
         "10", "18.00", "6.00", None),
    Spec(EN_AU, "Murray Valley Irrigation Pty Ltd", "220 River Rd, Mildura VIC 3500", "ABN 33 109 442 018",
         "MVI-0098", date(2026, 3, 6),
         (L("Drip line 16 mm (100 m)", "3", "86.00"), L("Pressure regulator 1/2 in", "10", "12.45")),
         "10", "0.00", "0.00", None),
    Spec(EN_AU, "Swan Hills Electrical Pty Ltd", "5 Kent Pl, Perth WA 6000", "ABN 70 551 009 874",
         "SHE-1206", date(2026, 4, 21),
         (L("Cable 2.5 mm² (100 m)", "2", "142.00"), L("RCD 30 mA 2-pole", "4", "58.30")),
         "10", "25.00", "15.00", None),
    # German
    Spec(DE, "Müller Bürotechnik GmbH", "Industriestraße 12, 70565 Stuttgart", "DE 287 561 034",
         "RE-2026-0318", date(2026, 3, 2),
         (L("Bürostuhl ergonomisch", "3", "289.00"), L("Druckerpapier A4 (5 Pakete)", "12", "9.80")),
         "19", "35.90", "0.00", "DAP"),
    Spec(DE, "Elbe Werkzeug & Stahl GmbH", "Hafenring 8, 20457 Hamburg", "DE 118 904 277",
         "EWS-88412", date(2026, 2, 8),
         (L("Bohrer HSS-G 8 mm", "25", "3.40"), L("Schleifscheibe 125 mm", "50", "1.15")),
         "19", "0.00", "12.00", None),
    Spec(DE, "Rhein Verpackung GmbH", "Am Kanal 41, 50667 Köln", "DE 259 003 816",
         "RV-7-2231", date(2026, 4, 9),
         (L("Wellpappe-Kartons 60x40 cm", "120", "1.25"), L("Klebeband 50 m transparent", "30", "2.10")),
         "19", "48.00", "5.00", None, poor_scan=True),
    # French
    Spec(FR, "Atelier Rhône Mécanique SARL", "12 rue des Forges, 69007 Lyon", "FR 32 482 915 376",
         "FAC-2026-0457", date(2026, 1, 27),
         (L("Roulement à billes 6205", "16", "11.40"), L("Huile hydraulique 5 L", "4", "34.75")),
         "20", "29.00", "0.00", "DAP"),
    Spec(FR, "Océan Textiles SAS", "3 quai de la Joliette, 13002 Marseille", "FR 58 917 204 663",
         "OT-22019", date(2026, 2, 24),
         (L("Tissu coton 140 cm (mètre)", "1200", "4.85"), L("Fil à coudre polyester", "60", "2.30")),
         "20", "150.00", "25.00", "FCA"),
    Spec(FR, "Vosges Bois Artisan SARL", "27 route de Colmar, 88000 Épinal", "FR 74 330 118 572",
         "VBA-0311", date(2026, 3, 17),
         (L("Planche chêne 27 mm", "14", "62.00"), L("Vis bois 5x60 (boîte)", "8", "7.90")),
         "5.5", "40.00", "0.00", None),
    # Spanish
    Spec(ES, "Levante Suministros Industriales S.L.", "Calle Industria 23, 46988 Paterna, Valencia", "ES B46 221 508",
         "LSI-2026-1184", date(2026, 2, 14),
         (L("Guantes de trabajo talla L (caja)", "15", "18.90"), L("Gafas de seguridad", "40", "4.25")),
         "21", "22.50", "0.00", None),
    Spec(ES, "Castilla Graneles y Piensos S.A.", "Polígono Norte, Parcela 8, 47012 Valladolid", "ES A47 005 136",
         "CGP-77310", date(2026, 3, 9),
         (L("Pienso cerdo engorde (saco 25 kg)", "60", "21.60"), L("Sal mineral bloque 5 kg", "100", "1.35")),
         "10", "90.00", "0.00", None),
    Spec(ES, "Tramontana Náutica S.L.", "Puerto Deportivo s/n, 07015 Palma de Mallorca", "ES B07 332 694",
         "TN-0455", date(2026, 4, 2),
         (L("Cabo de amarre 12 mm (50 m)", "4", "68.00"), L("Defensa náutica 60 cm", "6", "23.50")),
         "21", "0.00", "18.00", None, poor_scan=True),
    # Italian
    Spec(IT, "Padana Meccanica S.r.l.", "Via dell'Artigianato 9, 40138 Bologna", "IT 02841750378",
         "PM-2026/0412", date(2026, 1, 30),
         (L("Cuscinetto SKF 6308", "10", "26.40"), L("Olio lubrificante 1 L", "24", "7.85")),
         "22", "30.00", "0.00", "DAP"),
    Spec(IT, "Adriatica Imballaggi S.p.A.", "Zona Industriale Nord, 60044 Fabriano (AN)", "IT 00617230422",
         "AI-88731", date(2026, 2, 19),
         (L("Film estensibile 500 mm", "30", "6.20"), L("Scatole cartone 50x40x30", "500", "0.84")),
         "22", "0.00", "20.00", None),
    Spec(IT, "Lombardia Ferramenta S.r.l.", "Via Monte Rosa 14, 20149 Milano", "IT 09518830155",
         "LF-3307", date(2026, 3, 25),
         (L("Viti inox M6 (confezione)", "12", "9.10"), L("Disco da taglio 115 mm", "40", "1.60")),
         "22", "16.50", "0.00", None),
    # Portuguese (Portugal)
    Spec(PT, "Douro Ferragens Lda.", "Rua do Comércio 45, 4050-200 Porto", "PT 507 318 264",
         "DF-2026-0931", date(2026, 2, 5),
         (L("Parafuso autoperfurante 4,8x35", "500", "0.12"), L("Broca para metal 6 mm", "12", "4.90")),
         "23", "12.00", "0.00", None),
    Spec(PT, "Algarve Frio Técnico Lda.", "Zona Industrial de Loulé, Lote 7, 8100-000 Loulé", "PT 510 224 987",
         "AFT-1187", date(2026, 3, 11),
         (L("Compressor 1,5 CV", "2", "389.00"), L("Filtro de ar secagem", "6", "22.40")),
         "23", "45.00", "10.00", "DAP"),
    Spec(PT, "Minho Azeites Lda.", "Quinta do Vale s/n, 4990-000 Ponte de Lima", "PT 502 886 371",
         "MAZ-0042", date(2026, 4, 6),
         (L("Azeite virgem extra 5 L", "24", "19.80"), L("Caixa de cartão 6 unid.", "20", "1.10")),
         "23", "0.00", "0.00", None),
    # Dutch
    Spec(NL, "Zaandam Techniek B.V.", "Westzijde 88, 1506 DN Zaandam", "NL 8512.44.771.B01",
         "ZT-240617", date(2026, 2, 26),
         (L("Kabelgoot 60x100 mm (2 m)", "18", "13.75"), L("Montageset kabelbinders", "5", "8.20")),
         "21", "19.95", "0.00", None),
    Spec(NL, "Utrechtse Groenvoorziening B.V.", "Biltstraat 300, 3572 AE Utrecht", "NL 003217890B01",
         "UG-5528", date(2026, 3, 3),
         (L("Grond potting 40 L", "50", "3.95"), L("Plantenbak kunststof 60 cm", "8", "24.50")),
         "21", "85.00", "15.00", None),
    Spec(NL, "Brabant Verpakkingen B.V.", "Industrieweg 5, 5405 AB Uden", "NL 821044563B01",
         "BV-1190", date(2026, 4, 14),
         (L("Vouwdoos A4 (100 stuks)", "15", "41.00"), L("Vulmateriaal papier 10 kg", "6", "18.75")),
         "21", "0.00", "9.00", None),
]


# ---------- money and date formatting -------------------------------------

def quantize(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def fmt_money(amount: Decimal, style: str) -> str:
    base = f"{amount:,.2f}"  # 1,234.56
    if style == "us":
        return base
    if style == "eu":  # 1.234,56
        return base.replace(",", "\x01").replace(".", ",").replace("\x01", ".")
    if style == "fr":  # 1 234,56 with a no-break space
        return base.replace(",", "\u00a0").replace(".", ",")
    raise ValueError(style)


def display_amount(amount: Decimal, loc: Locale) -> str:
    text = fmt_money(amount, loc.style)
    if loc.style == "us":
        return f"{loc.symbol}{text}"
    return f"{text} {loc.symbol}"


# ---------- expected answers ----------------------------------------------

def expected_for(spec: Spec, file_name: str) -> dict:
    line_items = []
    subtotal = Decimal(0)
    for line in spec.lines:
        line_total = quantize(Decimal(line.quantity) * Decimal(line.unit_price))
        subtotal += line_total
        line_items.append({
            "description": line.description,
            "quantity": line.quantity,
            "unit_price": line.unit_price,
            "line_total": str(line_total),
        })
    tax = quantize(subtotal * Decimal(spec.tax_rate) / Decimal(100))
    freight = Decimal(spec.freight)
    handling = Decimal(spec.handling)
    total = subtotal + tax + freight + handling
    return {
        "file": file_name,
        "synthetic": True,
        "language": spec.locale.language,
        "locale": spec.locale.locale,
        "scan_quality": "poor" if spec.poor_scan else "clean",
        "invoice": {
            "vendor_name": spec.vendor,
            "vendor_tax_id": spec.tax_id,
            "invoice_number": spec.number,
            "invoice_date": spec.invoice_date.isoformat(),
            "currency": spec.locale.currency,
            "line_items": line_items,
            "tax": str(tax),
            "freight": str(freight),
            "handling": str(handling),
            "incoterms": spec.incoterms,
            "total": str(total),
        },
    }


# ---------- PDF rendering (stdlib only) -----------------------------------

def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class _Page:
    def __init__(self) -> None:
        self.ops: list[str] = []

    def text(self, x: float, y: float, s: str, size: float = 10, bold: bool = False) -> None:
        font = "F2" if bold else "F1"
        self.ops.append(f"BT /{font} {size} Tf {x} {y} Td ({_pdf_escape(s)}) Tj ET")

    def content(self, skew: bool) -> bytes:
        body = "\n".join(self.ops)
        if skew:  # slight rotation and offset, to imitate a crooked scan
            body = f"q 0.996 0.035 -0.035 0.996 6 -5 cm\n{body}\nQ"
        return body.encode("cp1252")


def _pdf_document(content: bytes) -> bytes:
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 6 0 R "
         b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> >>"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_at}\n%%EOF\n").encode()
    return bytes(out)


def render_pdf(spec: Spec) -> bytes:
    lb = spec.locale.labels
    page = _Page()
    page.text(50, 812, lb["supplier"], size=8)
    page.text(50, 798, spec.vendor, size=13, bold=True)
    page.text(50, 783, spec.address, size=9)
    page.text(50, 769, spec.tax_id, size=9)

    page.text(370, 798, lb["title"], size=20, bold=True)
    page.text(370, 774, f"{lb['number']}: {spec.number}", size=9.5)
    page.text(370, 760, f"{lb['date']}: {spec.invoice_date.strftime(spec.locale.date_format)}", size=9.5)

    header_y = 700
    page.text(50, header_y, lb["description"], size=9, bold=True)
    page.text(330, header_y, lb["qty"], size=9, bold=True)
    page.text(385, header_y, lb["unit"], size=9, bold=True)
    page.text(490, header_y, lb["amount"], size=9, bold=True)

    y = header_y - 18
    subtotal = Decimal(0)
    for line in spec.lines:
        line_total = quantize(Decimal(line.quantity) * Decimal(line.unit_price))
        subtotal += line_total
        page.text(50, y, line.description, size=9.5)
        page.text(330, y, line.quantity, size=9.5)
        page.text(385, y, display_amount(Decimal(line.unit_price), spec.locale), size=9.5)
        page.text(490, y, display_amount(line_total, spec.locale), size=9.5)
        y -= 18

    tax = quantize(subtotal * Decimal(spec.tax_rate) / Decimal(100))
    freight = Decimal(spec.freight)
    handling = Decimal(spec.handling)
    total = subtotal + tax + freight + handling

    y -= 12
    rows = [
        (lb["subtotal"], subtotal, False),
        (lb["freight"], freight, False),
        (lb["handling"], handling, False),
        (f"{spec.locale.tax_label} {spec.tax_rate}%", tax, False),
        (lb["total"], total, True),
    ]
    for label, amount, bold in rows:
        page.text(385, y, label, size=9.5, bold=bold)
        page.text(490, y, display_amount(amount, spec.locale), size=9.5, bold=bold)
        y -= 16

    if spec.incoterms:
        page.text(50, 110, f"Incoterms: {spec.incoterms}", size=9)

    return _pdf_document(page.content(skew=spec.poor_scan))


# ---------- main ----------------------------------------------------------

def main() -> None:
    per_locale: dict[str, int] = {}
    for spec in SPECS:
        key = spec.locale.locale.lower()
        per_locale[key] = per_locale.get(key, 0) + 1
        stem = f"{key}-{per_locale[key]:02d}"
        (OUT_DIR / f"{stem}.pdf").write_bytes(render_pdf(spec))
        expected = expected_for(spec, f"{stem}.pdf")
        (OUT_DIR / f"{stem}.json").write_text(
            json.dumps(expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    print(f"wrote {len(SPECS)} samples to {OUT_DIR}")


if __name__ == "__main__":
    main()
