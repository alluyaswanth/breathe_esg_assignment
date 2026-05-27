"""
Orchestration layer: takes a file, routes to the right parser,
normalizes results into EmissionRecord objects, and saves to DB.
"""

from decimal import Decimal
from django.utils import timezone
from django.contrib.auth.models import User
from emissions.models import (
    EmissionRecord, IngestionBatch, ParseError, EmissionFactor, UnitConversion
)
from .parsers.sap_parser import parse_sap_flat_file
from .parsers.utility_parser import parse_utility_csv
from .parsers.travel_parser import parse_travel_csv
import logging

logger = logging.getLogger(__name__)

# Unit conversion factors to canonical units
UNIT_CONVERSION = {
    # Volume → litres
    'L': Decimal('1'),
    'LTR': Decimal('1'),
    'LITRE': Decimal('1'),
    'GAL': Decimal('3.785411784'),
    'M3': Decimal('1000'),
    'M³': Decimal('1000'),
    # Mass → kg
    'KG': Decimal('1'),
    'G': Decimal('0.001'),
    'TO': Decimal('1000'),     # SAP metric tonne code
    'MT': Decimal('1000'),
    'T': Decimal('1000'),
    'LB': Decimal('0.453592'),
    'LBS': Decimal('0.453592'),
    # Energy → kWh
    'KWH': Decimal('1'),
    'MWH': Decimal('1000'),
    'GJ': Decimal('277.778'),
    # Already canonical
    'KM': Decimal('1'),
}

# Emission factors: activity_type → (factor kgCO2e/unit, canonical_unit, scope)
# Sources: DEFRA 2023, GHG Protocol, IEA 2023 grid factors
EMISSION_FACTORS = {
    'diesel': (Decimal('2.68802'), 'L', 1),
    'petrol': (Decimal('2.31490'), 'L', 1),
    'natural_gas': (Decimal('2.03987'), 'kg', 1),
    'heavy_fuel_oil': (Decimal('3.17900'), 'kg', 1),
    'lng': (Decimal('2.75460'), 'kg', 1),
    'cng': (Decimal('2.57060'), 'kg', 1),
    'grid_electricity_IN': (Decimal('0.82000'), 'kWh', 2),   # IEA India 2023 grid factor
    'grid_electricity_GB': (Decimal('0.23314'), 'kWh', 2),   # DEFRA 2023 UK grid
    'grid_electricity_US': (Decimal('0.38600'), 'kWh', 2),   # EPA eGRID 2023 US average
    'grid_electricity_DE': (Decimal('0.38500'), 'kWh', 2),   # Germany 2023
    'purchased_goods_general': (Decimal('0.00000'), 'kg', 3),  # No factor — flag for manual entry
}

ANOMALY_THRESHOLDS = {
    'diesel': (Decimal('0'), Decimal('50000')),       # litres per batch row
    'petrol': (Decimal('0'), Decimal('20000')),
    'natural_gas': (Decimal('0'), Decimal('100000')), # kg
    'grid_electricity_IN': (Decimal('0'), Decimal('500000')),  # kWh
    'travel_flight': (Decimal('0'), Decimal('20000')),  # km
}


def convert_to_canonical(quantity: Decimal, unit: str) -> tuple:
    """Returns (canonical_quantity, canonical_unit, was_converted)."""
    unit_upper = unit.strip().upper() if unit else ''
    factor = UNIT_CONVERSION.get(unit_upper)
    if factor:
        return quantity * factor, unit_upper, True
    return quantity, unit, False


def get_or_create_emission_factor(activity_type: str, scope: int, tenant=None):
    """
    Fetch emission factor from DB; seed from our static table if not found.
    """
    try:
        return EmissionFactor.objects.get(activity_type=activity_type, scope=scope)
    except EmissionFactor.DoesNotExist:
        if activity_type in EMISSION_FACTORS:
            factor_val, unit, _ = EMISSION_FACTORS[activity_type]
            ef = EmissionFactor.objects.create(
                activity_type=activity_type,
                scope=scope,
                factor_kg_co2e_per_unit=factor_val,
                canonical_unit=unit,
                source='DEFRA 2023 / IEA 2023',
            )
            return ef
        return None


def detect_anomaly(activity_type: str, quantity: Decimal) -> tuple:
    """Returns (has_anomaly, reason)."""
    thresholds = ANOMALY_THRESHOLDS.get(activity_type)
    if thresholds:
        low, high = thresholds
        if quantity < low:
            return True, f"Quantity {quantity} below minimum threshold {low}"
        if quantity > high:
            return True, f"Quantity {quantity} exceeds maximum threshold {high} — verify data"
    return False, ''


def ingest_batch(batch: IngestionBatch, file_content: bytes, country_code: str = 'IN') -> dict:
    """
    Main entry point. Parses file, creates EmissionRecords and ParseErrors.
    Returns summary dict.
    """
    batch.status = 'processing'
    batch.save()

    try:
        if batch.source_type == 'sap_idoc':
            parsed_rows = parse_sap_flat_file(file_content)
        elif batch.source_type == 'utility_csv':
            parsed_rows = parse_utility_csv(file_content, country_code=country_code)
        elif batch.source_type == 'travel_csv':
            parsed_rows = parse_travel_csv(file_content)
        else:
            batch.status = 'failed'
            batch.error_summary = {'error': f'Unknown source type: {batch.source_type}'}
            batch.save()
            return {'success': False}
    except Exception as e:
        batch.status = 'failed'
        batch.error_summary = {'error': str(e)}
        batch.save()
        raise

    batch.row_count_raw = len(parsed_rows)
    success_count = 0
    fail_count = 0
    records_to_create = []
    errors_to_create = []

    for row_result in parsed_rows:
        row_num = row_result.get('row', 0)
        errors = row_result.get('errors', [])
        warnings = row_result.get('warnings', [])
        skip = row_result.get('skip', False)

        if skip:
            continue

        if errors:
            errors_to_create.append(ParseError(
                batch=batch,
                row_number=row_num,
                raw_row=row_result.get('raw', {}),
                error_type='parse_error',
                error_detail='; '.join(errors),
            ))
            fail_count += 1
            continue

        parsed = row_result.get('parsed')
        if not parsed:
            fail_count += 1
            continue

        # Unit normalization
        raw_qty = parsed.get('quantity') or parsed.get('raw_consumption') or parsed.get('normalized_kwh')
        raw_unit = parsed.get('raw_unit', '')

        if raw_qty is not None:
            norm_qty, norm_unit, _ = convert_to_canonical(raw_qty, raw_unit)
        else:
            norm_qty = None
            norm_unit = raw_unit

        # For utility, already in kWh
        if batch.source_type == 'utility_csv':
            norm_qty = parsed.get('normalized_kwh')
            norm_unit = 'kWh'
            raw_qty = parsed.get('raw_consumption')
            raw_unit = parsed.get('raw_unit', 'kWh')

        activity_type = parsed.get('activity_type', '')
        scope = parsed.get('scope', 3)
        category = parsed.get('category', 'procurement')

        # Get emission factor
        ef = get_or_create_emission_factor(activity_type, scope)

        # Calculate CO2e
        if parsed.get('co2e_kg') is not None:
            # Travel parser pre-calculates
            co2e_kg = parsed['co2e_kg']
        elif ef and norm_qty and ef.factor_kg_co2e_per_unit > 0:
            co2e_kg = (ef.factor_kg_co2e_per_unit * norm_qty).quantize(Decimal('0.0001'))
        else:
            co2e_kg = None

        # Anomaly detection
        has_anomaly, anomaly_reason = False, ''
        if norm_qty:
            has_anomaly, anomaly_reason = detect_anomaly(activity_type, norm_qty)
        if warnings:
            has_anomaly = True
            anomaly_reason = (anomaly_reason + '; ' if anomaly_reason else '') + '; '.join(warnings)

        activity_date = parsed.get('activity_date') or parsed.get('posting_date')
        period_start = parsed.get('period_start') or activity_date
        period_end = parsed.get('period_end') or activity_date

        record = EmissionRecord(
            tenant=batch.tenant,
            batch=batch,
            scope=scope,
            category=category,
            activity_type=activity_type,
            activity_date=activity_date,
            reporting_period_start=period_start,
            reporting_period_end=period_end,
            facility_code=parsed.get('plant', ''),
            facility_name=parsed.get('facility_name', ''),
            cost_center=parsed.get('cost_center', ''),
            country_code=parsed.get('country_code', ''),
            raw_quantity=raw_qty,
            raw_unit=raw_unit,
            raw_description=parsed.get('description', '') or parsed.get('vendor', ''),
            raw_source_id=parsed.get('source_id', ''),
            normalized_quantity=norm_qty,
            normalized_unit=norm_unit,
            co2e_kg=co2e_kg,
            emission_factor_used=ef,
            has_anomaly=has_anomaly,
            anomaly_reason=anomaly_reason,
            review_status='pending',
        )
        records_to_create.append(record)
        success_count += 1

    EmissionRecord.objects.bulk_create(records_to_create)
    ParseError.objects.bulk_create(errors_to_create)

    batch.row_count_success = success_count
    batch.row_count_failed = fail_count
    batch.status = 'completed' if fail_count == 0 else 'partial'
    batch.save()

    return {
        'success': True,
        'total': batch.row_count_raw,
        'created': success_count,
        'failed': fail_count,
    }
