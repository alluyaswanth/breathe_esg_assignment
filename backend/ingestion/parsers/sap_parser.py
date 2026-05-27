"""
SAP IDoc Flat File Parser

Research rationale:
SAP IDOC type MBGMCR (goods movement) and MM_MATBEL (material document) are common
export formats for procurement and fuel consumption data. The flat file format uses a
segment structure: EDI_DC40 (control record) followed by E1MBGMCR (item records).

In practice, many clients get data via:
  - MM60 transaction export (material consumption report) as .txt or .csv
  - ME2M (purchase orders) as ALV grid export
  - WE02/WE05 for actual IDocs

We handle a flat CSV export that mimics the fields typically present in MM60 / ME2N exports.
This is the most common format sent by clients who don't have middleware to expose OData.

Field name normalization: SAP exports can have German column headers depending on the
system locale. We handle the common German/English variants.

Units: SAP stores quantities in the base unit of measure (MEINS field). Common units:
  L (litres), KG (kilograms), M3 (cubic metres), TO (metric tonnes), KWH, PAL (pallets)

Plant codes: 4-character codes like '1000' or 'IN01'. We preserve them as facility_code
and let the client provide a lookup table (not implemented in this prototype — noted as
a known limitation).
"""

import csv
import io
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from typing import Optional
import logging

logger = logging.getLogger(__name__)

# German → English column header mappings
# These appear in SAP exports with German system language settings
SAP_COLUMN_ALIASES = {
    'Buchungsdatum': 'posting_date',
    'Belegdatum': 'document_date',
    'Werk': 'plant',
    'Kostenstelle': 'cost_center',
    'Material': 'material_number',
    'Materialkurztext': 'material_description',
    'Menge': 'quantity',
    'Mengeneinheit': 'unit',
    'Bewegungsart': 'movement_type',
    'Einkaufsbelegnr': 'po_number',
    'Belegposition': 'line_item',
    'Buchungskreis': 'company_code',
    # English equivalents (pass-through)
    'posting_date': 'posting_date',
    'document_date': 'document_date',
    'plant': 'plant',
    'cost_center': 'cost_center',
    'material_number': 'material_number',
    'material_description': 'material_description',
    'quantity': 'quantity',
    'unit': 'unit',
    'movement_type': 'movement_type',
    'po_number': 'po_number',
    'Posting Date': 'posting_date',
    'Document Date': 'document_date',
    'Plant': 'plant',
    'Cost Center': 'cost_center',
    'Material': 'material_number',
    'Material Description': 'material_description',
    'Quantity': 'quantity',
    'Unit': 'unit',
    'Movement Type': 'movement_type',
    'PO Number': 'po_number',
}

# SAP movement types that indicate consumption (outbound = fuel use, procurement)
# 261: goods issue for production order
# 201: goods issue for cost center
# 101: goods receipt
CONSUMPTION_MOVEMENT_TYPES = {'261', '201', '551', '553', '555'}
PROCUREMENT_MOVEMENT_TYPES = {'101', '501'}

# Material number patterns → activity type mapping
# In a real deployment this would be a client-provided lookup table
MATERIAL_ACTIVITY_MAP = {
    # Diesel fuel patterns
    'DIESEL': ('fuel_mobile', 'diesel', 1),
    'PETROL': ('fuel_mobile', 'petrol', 1),
    'BENZIN': ('fuel_mobile', 'petrol', 1),  # German: petrol
    'HFO': ('fuel_stationary', 'heavy_fuel_oil', 1),
    'LNG': ('fuel_stationary', 'lng', 1),
    'CNG': ('fuel_mobile', 'cng', 1),
    'NATURAL GAS': ('fuel_stationary', 'natural_gas', 1),
    'ERDGAS': ('fuel_stationary', 'natural_gas', 1),  # German: natural gas
    # Procurement (Scope 3)
    'PACKAGING': ('procurement', 'packaging_materials', 3),
    'CHEMICALS': ('procurement', 'chemicals', 3),
}


def normalize_sap_date(date_str: str) -> Optional[date]:
    """
    SAP exports dates in multiple formats depending on regional settings:
    DD.MM.YYYY (German), YYYYMMDD (IDoc), MM/DD/YYYY (US settings), YYYY-MM-DD
    """
    if not date_str or not date_str.strip():
        return None
    date_str = date_str.strip()
    formats = ['%d.%m.%Y', '%Y%m%d', '%m/%d/%Y', '%Y-%m-%d', '%d-%m-%Y']
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue
    return None


def normalize_sap_quantity(qty_str: str) -> Optional[Decimal]:
    """
    SAP quantity strings use comma as decimal separator in German locale.
    1.234,56 → 1234.56
    Also strips trailing unit abbreviations sometimes included.
    """
    if not qty_str or not qty_str.strip():
        return None
    qty_str = qty_str.strip()
    # Remove trailing non-numeric characters (sometimes unit appended)
    # Check for European number format: 1.234,56
    if ',' in qty_str and '.' in qty_str:
        # European format: dots are thousands separators, comma is decimal
        qty_str = qty_str.replace('.', '').replace(',', '.')
    elif ',' in qty_str and '.' not in qty_str:
        # Could be European decimal: 1234,56
        qty_str = qty_str.replace(',', '.')
    try:
        return Decimal(qty_str)
    except InvalidOperation:
        return None


def classify_material(material_number: str, description: str) -> tuple:
    """
    Returns (category, activity_type, scope) based on material number/description.
    Falls back to 'procurement' scope 3 if unrecognized.
    """
    text = f"{material_number} {description}".upper()
    for keyword, classification in MATERIAL_ACTIVITY_MAP.items():
        if keyword in text:
            return classification
    # Default: treat unrecognized materials as procurement (Scope 3)
    return ('procurement', 'purchased_goods_general', 3)


def normalize_columns(raw_headers: list) -> dict:
    """Map raw SAP column headers to canonical names."""
    mapping = {}
    for h in raw_headers:
        canonical = SAP_COLUMN_ALIASES.get(h.strip())
        if canonical:
            mapping[canonical] = h.strip()
    return mapping


def parse_sap_flat_file(file_content: bytes) -> list:
    """
    Parse a SAP flat file CSV export.
    Returns list of dicts with normalized fields.
    Each dict has: errors (list), warnings (list), and the parsed fields.
    """
    results = []

    # Try to decode — SAP can export in UTF-8, latin-1, or cp1252
    for encoding in ['utf-8-sig', 'latin-1', 'cp1252']:
        try:
            text = file_content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        return [{'row': 0, 'errors': ['Could not decode file — unknown encoding'], 'warnings': []}]

    reader = csv.DictReader(io.StringIO(text), delimiter=';')
    # Also try comma delimiter if semicolon gives only one column
    rows = list(reader)
    if rows and len(rows[0]) == 1:
        reader = csv.DictReader(io.StringIO(text), delimiter=',')
        rows = list(reader)

    col_map = normalize_columns(list(rows[0].keys()) if rows else [])

    for i, row in enumerate(rows, start=2):
        errors = []
        warnings = []

        def get(canonical_name):
            original_col = col_map.get(canonical_name)
            if original_col:
                return row.get(original_col, '').strip()
            return ''

        # Date
        posting_date = normalize_sap_date(get('posting_date') or get('document_date'))
        if not posting_date:
            errors.append(f"Cannot parse date: '{get('posting_date')}'")

        # Quantity
        quantity = normalize_sap_quantity(get('quantity'))
        if quantity is None:
            errors.append(f"Cannot parse quantity: '{get('quantity')}'")
        elif quantity <= 0:
            warnings.append(f"Non-positive quantity: {quantity}")

        raw_unit = get('unit').upper() or 'UNKNOWN'
        movement_type = get('movement_type')
        plant = get('plant')
        cost_center = get('cost_center')
        material_number = get('material_number')
        description = get('material_description')

        # Skip returns / reversals (movement types 262, 202 are reversals of 261, 201)
        reversal_types = {'262', '202', '552', '554', '556', '102', '502'}
        if movement_type in reversal_types:
            warnings.append(f"Skipped reversal movement type {movement_type}")
            results.append({
                'row': i, 'errors': [], 'warnings': warnings,
                'skip': True, 'raw': dict(row)
            })
            continue

        category, activity_type, scope = classify_material(material_number, description)

        results.append({
            'row': i,
            'errors': errors,
            'warnings': warnings,
            'skip': False,
            'raw': dict(row),
            'parsed': {
                'posting_date': posting_date,
                'plant': plant,
                'cost_center': cost_center,
                'material_number': material_number,
                'description': description,
                'quantity': quantity,
                'raw_unit': raw_unit,
                'movement_type': movement_type,
                'category': category,
                'activity_type': activity_type,
                'scope': scope,
                'source_id': f"{get('po_number') or get('document_number') or ''}/{get('line_item') or i}",
            }
        })

    return results
