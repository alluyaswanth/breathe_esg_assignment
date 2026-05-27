"""
Utility Data Parser — Electricity Portal CSV Export

Research rationale:
Utility portals in India (BESCOM, MSEDCL, TATA Power) and globally (EDF, E.ON, Enel)
offer CSV exports from their customer portals. The format is not standardized but
common fields include: account number, meter ID, billing period, consumption (kWh),
demand (kVA), tariff category, and charges.

We handle a portal CSV because:
1. PDF bills require OCR — brittle and not suitable for bulk ingestion
2. Utility APIs exist (Green Button / ESPI standard in the US, no equivalent in India)
   but are rarely enabled by Indian utilities
3. Portal CSV is what facilities teams actually use

Key complexity this parser handles:
- Billing periods that don't align with calendar months
  (e.g. Aug 17 – Sep 16 billing period spanning two reporting months)
- Multiple meters per facility on one export
- Mixed units (some utilities report in units = 10 kWh, others in kWh directly)
- TOD (time-of-day) tariffs producing multiple rows per billing period
- Reactive energy rows that should be excluded from consumption totals
"""

import csv
import io
from datetime import datetime, date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Optional
import logging

logger = logging.getLogger(__name__)

# Column header aliases — utility portals are inconsistent
UTILITY_COLUMN_ALIASES = {
    # Meter identification
    'Account Number': 'account_number',
    'Account No': 'account_number',
    'Consumer No': 'account_number',
    'Consumer Number': 'account_number',
    'Meter Number': 'meter_id',
    'Meter No': 'meter_id',
    'Meter ID': 'meter_id',
    'Meter Serial': 'meter_id',
    # Location
    'Site Name': 'site_name',
    'Facility': 'facility_name',
    'Address': 'address',
    'Division': 'division',
    # Period
    'Bill From': 'period_start',
    'Billing From': 'period_start',
    'From Date': 'period_start',
    'Bill To': 'period_end',
    'Billing To': 'period_end',
    'To Date': 'period_end',
    'Bill Date': 'bill_date',
    'Invoice Date': 'bill_date',
    # Consumption
    'Units Consumed': 'units_consumed',
    'Consumption (kWh)': 'units_consumed',
    'Consumption': 'units_consumed',
    'Energy (kWh)': 'units_consumed',
    'Active Energy': 'units_consumed',
    'kWh': 'units_consumed',
    # Unit of measure
    'UOM': 'unit',
    'Unit': 'unit',
    'Units': 'unit',
    # Tariff
    'Tariff': 'tariff',
    'Tariff Category': 'tariff',
    'Rate': 'tariff',
    'Supply Type': 'tariff',
}

# Row types to exclude — reactive energy, demand charges are not consumption
EXCLUDE_ROW_TYPES = {'reactive', 'demand', 'kvar', 'kvah demand', 'power factor'}


def normalize_utility_date(date_str: str) -> Optional[date]:
    """Utility portals use various date formats."""
    if not date_str or not date_str.strip():
        return None
    date_str = date_str.strip()
    formats = [
        '%d/%m/%Y', '%m/%d/%Y', '%Y-%m-%d', '%d-%m-%Y',
        '%d %b %Y', '%d %B %Y', '%b %d, %Y', '%B %d, %Y',
        '%d.%m.%Y', '%Y/%m/%d',
    ]
    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue
    return None


def normalize_unit_to_kwh(quantity: Decimal, unit: str) -> tuple:
    """
    Convert to kWh. Returns (converted_quantity, canonical_unit, conversion_factor).
    
    Some BESCOM/MSEDCL exports report in 'units' where 1 unit = 1 kWh.
    Some industrial meters report in MWh or GJ.
    """
    unit = unit.strip().upper() if unit else 'KWH'
    unit_map = {
        'KWH': (Decimal('1'), 'kWh'),
        'UNIT': (Decimal('1'), 'kWh'),      # 1 unit = 1 kWh in Indian utility context
        'UNITS': (Decimal('1'), 'kWh'),
        'MWH': (Decimal('1000'), 'kWh'),
        'GWH': (Decimal('1000000'), 'kWh'),
        'GJ': (Decimal('277.778'), 'kWh'),  # 1 GJ = 277.778 kWh
        'MMBTU': (Decimal('293.071'), 'kWh'),
    }
    factor, canonical = unit_map.get(unit, (Decimal('1'), unit.lower()))
    return quantity * factor, canonical, factor


def split_billing_period(period_start: date, period_end: date, quantity: Decimal) -> list:
    """
    When a billing period spans two calendar months, pro-rate the consumption
    by number of days in each month. 
    
    Returns list of (month_start, month_end, allocated_quantity) tuples.
    This matters for monthly GHG reporting.
    """
    if period_start.month == period_end.month and period_start.year == period_end.year:
        return [(period_start, period_end, quantity)]

    # Multi-month span — split by calendar month boundaries
    results = []
    total_days = (period_end - period_start).days + 1
    current = period_start

    while current <= period_end:
        # End of current month
        if current.month == 12:
            month_end = date(current.year + 1, 1, 1) - timedelta(days=1)
        else:
            month_end = date(current.year, current.month + 1, 1) - timedelta(days=1)

        chunk_end = min(month_end, period_end)
        chunk_days = (chunk_end - current).days + 1
        allocated = quantity * Decimal(chunk_days) / Decimal(total_days)

        results.append((current, chunk_end, allocated.quantize(Decimal('0.0001'))))
        current = chunk_end + timedelta(days=1)

    return results


def normalize_columns(headers: list) -> dict:
    """Map raw headers to canonical names."""
    mapping = {}
    for h in headers:
        canonical = UTILITY_COLUMN_ALIASES.get(h.strip())
        if canonical:
            mapping[canonical] = h.strip()
    return mapping


def parse_utility_csv(file_content: bytes, country_code: str = 'IN') -> list:
    """
    Parse utility portal CSV export.
    Returns list of result dicts.
    """
    results = []

    for encoding in ['utf-8-sig', 'utf-8', 'latin-1']:
        try:
            text = file_content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        return [{'row': 0, 'errors': ['Cannot decode file'], 'warnings': []}]

    # Auto-detect delimiter — utility portals use both comma and semicolon
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    if rows and len(rows[0]) == 1:
        reader = csv.DictReader(io.StringIO(text), delimiter=';')
        rows = list(reader)
    if not rows:
        return [{'row': 0, 'errors': ['Empty file'], 'warnings': []}]

    col_map = normalize_columns(list(rows[0].keys()))

    for i, row in enumerate(rows, start=2):
        errors = []
        warnings = []

        def get(canonical):
            col = col_map.get(canonical)
            return row.get(col, '').strip() if col else ''

        # Skip reactive/demand rows
        tariff_val = get('tariff').lower()
        if any(excl in tariff_val for excl in EXCLUDE_ROW_TYPES):
            continue

        # Parse consumption
        raw_consumption_str = get('units_consumed')
        if not raw_consumption_str:
            errors.append("Missing consumption value")
            results.append({'row': i, 'errors': errors, 'warnings': warnings, 'raw': dict(row)})
            continue

        try:
            raw_consumption = Decimal(raw_consumption_str.replace(',', ''))
        except InvalidOperation:
            errors.append(f"Cannot parse consumption: '{raw_consumption_str}'")
            results.append({'row': i, 'errors': errors, 'warnings': warnings, 'raw': dict(row)})
            continue

        raw_unit = get('unit') or 'kWh'
        normalized_kwh, canonical_unit, _ = normalize_unit_to_kwh(raw_consumption, raw_unit)

        # Parse dates
        period_start = normalize_utility_date(get('period_start'))
        period_end = normalize_utility_date(get('period_end') or get('bill_date'))

        if not period_start or not period_end:
            errors.append(f"Cannot parse billing period: '{get('period_start')}' to '{get('period_end')}'")

        if not errors and period_end < period_start:
            errors.append(f"period_end {period_end} is before period_start {period_start}")

        # Anomaly detection: unusually high consumption
        if normalized_kwh > Decimal('100000'):
            warnings.append(f"Very high consumption: {normalized_kwh} kWh — verify meter multiplier")

        if not errors and period_start and period_end:
            # Split cross-month billing periods
            period_chunks = split_billing_period(period_start, period_end, normalized_kwh)
        else:
            period_chunks = [(period_start, period_end, normalized_kwh)]

        meter_id = get('meter_id') or get('account_number')
        facility_name = get('facility_name') or get('site_name')

        for chunk_start, chunk_end, chunk_kwh in period_chunks:
            results.append({
                'row': i,
                'errors': errors,
                'warnings': warnings,
                'raw': dict(row),
                'parsed': {
                    'activity_date': chunk_start,
                    'period_start': chunk_start,
                    'period_end': chunk_end,
                    'meter_id': meter_id,
                    'facility_name': facility_name,
                    'tariff': tariff_val,
                    'raw_consumption': raw_consumption,
                    'raw_unit': raw_unit,
                    'normalized_kwh': chunk_kwh,
                    'canonical_unit': canonical_unit,
                    'country_code': country_code,
                    'category': 'electricity',
                    'activity_type': f'grid_electricity_{country_code}',
                    'scope': 2,
                    'source_id': meter_id,
                }
            })

    return results
