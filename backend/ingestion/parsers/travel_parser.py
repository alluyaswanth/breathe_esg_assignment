"""
Corporate Travel Parser — Concur/Navan-style CSV Export

Research rationale:
Concur Travel (SAP Concur) is the dominant corporate travel platform for enterprise.
Navan (formerly TripActions) is the newer challenger. Both expose data via:
  - CSV/Excel expense report exports
  - API (Concur uses OAuth 2.0 + REST, Navan has GraphQL)

We chose CSV upload because:
1. API integration requires per-client OAuth setup and scope approval — not feasible in 4 days
2. Most finance/sustainability teams export to Excel for their own records anyway
3. The CSV format is well-documented in Concur's "Standard Accounting Extract" (SAE)

Concur Standard Accounting Extract fields we care about:
  - Report Entry Type (AIR, HTL, CAR, TRN = train)
  - Transaction Date
  - Vendor Name
  - Origin City/Airport, Destination City/Airport (for flights)
  - Distance (for car)
  - Amount (for hotels — we use spend-based estimation)

Distance calculation:
  When only airport codes are given, we use a great-circle approximation.
  A real deployment would hit a geo API (e.g. OurAirports) or a pre-seeded lookup table.
  We include a ~seeded table of common airport pairs here.

Emission factors by travel type:
  - Flights: DEFRA 2023 per passenger-km, with cabin class multiplier
    (Economy: 0.255 kgCO2e/pkm, Business: 0.765 kgCO2e/pkm)
  - Hotels: DEFRA spend-based, ~8.9 kgCO2e per £ spent (proxy; varies by region)
  - Ground transport: car rental 0.158 kgCO2e/km (average fleet per DEFRA)
  - Train: 0.041 kgCO2e/km
"""

import csv
import io
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from typing import Optional, Tuple
import math
import logging

logger = logging.getLogger(__name__)

# Common airport coordinates (lat, lon) for distance estimation
# A real deployment would use the full OurAirports dataset (~7000 airports)
AIRPORT_COORDS = {
    'BOM': (19.0887, 72.8679),   # Mumbai
    'DEL': (28.5562, 77.1000),   # Delhi
    'BLR': (13.1979, 77.7063),   # Bangalore
    'HYD': (17.2403, 78.4294),   # Hyderabad
    'MAA': (12.9900, 80.1693),   # Chennai
    'CCU': (22.6520, 88.4463),   # Kolkata
    'LHR': (51.4775, -0.4614),   # London Heathrow
    'JFK': (40.6413, -73.7781),  # New York JFK
    'SFO': (37.6213, -122.379),  # San Francisco
    'DXB': (25.2532, 55.3657),   # Dubai
    'SIN': (1.3644, 103.9915),   # Singapore
    'CDG': (49.0097, 2.5479),    # Paris CDG
    'FRA': (50.0379, 8.5622),    # Frankfurt
    'NRT': (35.7720, 140.3929),  # Tokyo Narita
    'PEK': (40.0799, 116.6031),  # Beijing
    'SYD': (-33.9399, 151.1753), # Sydney
    'GRU': (-23.4356, -46.4731), # Sao Paulo
    'JNB': (-26.1392, 28.2460),  # Johannesburg
    'ORD': (41.9742, -87.9073),  # Chicago O'Hare
    'LAX': (33.9425, -118.408),  # Los Angeles
}

# Emission factors (kgCO2e per unit)
TRAVEL_EMISSION_FACTORS = {
    'flight_economy_pkm': Decimal('0.255'),      # DEFRA 2023 per passenger-km
    'flight_business_pkm': Decimal('0.765'),     # 3x economy per DEFRA methodology
    'flight_first_pkm': Decimal('1.530'),        # 6x economy
    'flight_unknown_pkm': Decimal('0.320'),      # blended default
    'hotel_per_night': Decimal('31.5'),          # kgCO2e per room-night (DEFRA spend-based proxy)
    'car_rental_per_km': Decimal('0.158'),       # DEFRA average petrol car
    'taxi_per_km': Decimal('0.158'),
    'train_per_km': Decimal('0.041'),            # UK average rail, DEFRA
    'bus_per_km': Decimal('0.089'),
}

# Column header mappings for Concur Standard Accounting Extract and Navan exports
TRAVEL_COLUMN_ALIASES = {
    # Transaction type
    'Expense Type': 'expense_type',
    'Report Entry Type': 'expense_type',
    'Category': 'expense_type',
    'Type': 'expense_type',
    # Date
    'Transaction Date': 'transaction_date',
    'Travel Date': 'transaction_date',
    'Departure Date': 'transaction_date',
    'Date': 'transaction_date',
    # Vendor
    'Vendor Name': 'vendor',
    'Vendor': 'vendor',
    'Airline': 'vendor',
    'Hotel Name': 'vendor',
    # Travel legs (flights)
    'Origin': 'origin',
    'Departure City': 'origin',
    'From': 'origin',
    'Departure Airport': 'origin',
    'Destination': 'destination',
    'Arrival City': 'destination',
    'To': 'destination',
    'Arrival Airport': 'destination',
    # Cabin class
    'Class of Service': 'cabin_class',
    'Cabin Class': 'cabin_class',
    'Class': 'cabin_class',
    # Distance
    'Distance': 'distance_km',
    'Distance (km)': 'distance_km',
    'Miles': 'distance_miles',
    # Amount (for hotels)
    'Amount': 'amount',
    'Transaction Amount': 'amount',
    'Cost': 'amount',
    'Currency': 'currency',
    # Duration (hotels)
    'Nights': 'nights',
    'Duration': 'nights',
    # Employee
    'Employee Name': 'employee_name',
    'Traveler': 'employee_name',
    'Employee ID': 'employee_id',
    # Cost center
    'Cost Center': 'cost_center',
    'Department': 'cost_center',
}

# Expense type → category mapping
EXPENSE_TYPE_MAP = {
    'AIR': 'travel_flight',
    'AIRFARE': 'travel_flight',
    'FLIGHT': 'travel_flight',
    'AIRLINE': 'travel_flight',
    'HTL': 'travel_hotel',
    'HOTEL': 'travel_hotel',
    'ACCOMMODATION': 'travel_hotel',
    'LODGING': 'travel_hotel',
    'CAR': 'travel_ground',
    'CAR RENTAL': 'travel_ground',
    'RENTAL CAR': 'travel_ground',
    'TAXI': 'travel_ground',
    'RIDESHARE': 'travel_ground',
    'GROUND': 'travel_ground',
    'TRAIN': 'travel_ground',
    'RAIL': 'travel_ground',
    'BUS': 'travel_ground',
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in km."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2)**2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2)**2
    return 2 * R * math.asin(math.sqrt(a))


def estimate_flight_distance(origin_code: str, dest_code: str) -> Tuple[Optional[float], str]:
    """
    Estimate flight distance from airport codes.
    Returns (distance_km, method) where method indicates how it was calculated.
    """
    origin_code = origin_code.strip().upper()[:3]
    dest_code = dest_code.strip().upper()[:3]

    if origin_code in AIRPORT_COORDS and dest_code in AIRPORT_COORDS:
        lat1, lon1 = AIRPORT_COORDS[origin_code]
        lat2, lon2 = AIRPORT_COORDS[dest_code]
        dist = haversine_km(lat1, lon1, lat2, lon2)
        # Add 8% uplift for actual flight path vs great circle (DEFRA methodology)
        return dist * 1.08, 'haversine+uplift'
    return None, 'unknown_airports'


def normalize_cabin_class(cabin_str: str) -> str:
    cabin_str = cabin_str.strip().upper() if cabin_str else ''
    if any(w in cabin_str for w in ['BUSINESS', 'BUS', 'J', 'C']):
        return 'business'
    if any(w in cabin_str for w in ['FIRST', 'F']):
        return 'first'
    return 'economy'


def calculate_flight_co2e(distance_km: float, cabin_class: str, passengers: int = 1) -> Decimal:
    factor_key = f'flight_{cabin_class}_pkm'
    factor = TRAVEL_EMISSION_FACTORS.get(factor_key, TRAVEL_EMISSION_FACTORS['flight_unknown_pkm'])
    return (factor * Decimal(str(distance_km)) * passengers).quantize(Decimal('0.0001'))


def parse_travel_csv(file_content: bytes) -> list:
    results = []

    for encoding in ['utf-8-sig', 'utf-8', 'latin-1']:
        try:
            text = file_content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        return [{'row': 0, 'errors': ['Cannot decode file'], 'warnings': []}]

    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        return [{'row': 0, 'errors': ['Empty file'], 'warnings': []}]

    col_map = {}
    for h in (rows[0].keys() if rows else []):
        canonical = TRAVEL_COLUMN_ALIASES.get(h.strip())
        if canonical:
            col_map[canonical] = h.strip()

    for i, row in enumerate(rows, start=2):
        errors = []
        warnings = []

        def get(canonical):
            col = col_map.get(canonical)
            return row.get(col, '').strip() if col else ''

        # Parse date
        tx_date_str = get('transaction_date')
        tx_date = None
        for fmt in ['%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y', '%d-%m-%Y', '%d %b %Y']:
            try:
                tx_date = datetime.strptime(tx_date_str, fmt).date()
                break
            except (ValueError, TypeError):
                continue
        if not tx_date:
            errors.append(f"Cannot parse date: '{tx_date_str}'")

        expense_type_raw = get('expense_type').upper()
        category = EXPENSE_TYPE_MAP.get(expense_type_raw)
        if not category:
            # Try partial match
            for key, val in EXPENSE_TYPE_MAP.items():
                if key in expense_type_raw:
                    category = val
                    break
        if not category:
            warnings.append(f"Unrecognized expense type '{expense_type_raw}' — defaulting to ground")
            category = 'travel_ground'

        co2e_kg = None
        distance_km = None
        distance_method = None
        nights = None
        cabin_class = normalize_cabin_class(get('cabin_class'))

        if category == 'travel_flight':
            origin = get('origin')
            destination = get('destination')

            # Try explicit distance first
            dist_str = get('distance_km')
            if dist_str:
                try:
                    distance_km = float(dist_str.replace(',', ''))
                    distance_method = 'provided'
                except ValueError:
                    pass

            # Try miles conversion
            miles_str = get('distance_miles')
            if not distance_km and miles_str:
                try:
                    distance_km = float(miles_str.replace(',', '')) * 1.60934
                    distance_method = 'miles_converted'
                except ValueError:
                    pass

            # Fall back to airport code calculation
            if not distance_km and origin and destination:
                distance_km, distance_method = estimate_flight_distance(origin, destination)
                if distance_method == 'unknown_airports':
                    warnings.append(f"Unknown airport codes: {origin} → {destination}. CO2e not calculated.")

            if distance_km:
                co2e_kg = calculate_flight_co2e(distance_km, cabin_class)
            else:
                errors.append("Could not determine flight distance")

        elif category == 'travel_hotel':
            nights_str = get('nights')
            try:
                nights = int(float(nights_str)) if nights_str else 1
            except (ValueError, TypeError):
                nights = 1
                warnings.append(f"Cannot parse nights '{nights_str}', assuming 1")
            co2e_kg = TRAVEL_EMISSION_FACTORS['hotel_per_night'] * nights

        elif category == 'travel_ground':
            dist_str = get('distance_km')
            if dist_str:
                try:
                    distance_km = float(dist_str.replace(',', ''))
                    sub_type = expense_type_raw.lower()
                    if 'train' in sub_type or 'rail' in sub_type:
                        factor = TRAVEL_EMISSION_FACTORS['train_per_km']
                    elif 'bus' in sub_type:
                        factor = TRAVEL_EMISSION_FACTORS['bus_per_km']
                    else:
                        factor = TRAVEL_EMISSION_FACTORS['car_rental_per_km']
                    co2e_kg = factor * Decimal(str(distance_km))
                    distance_method = 'provided'
                except ValueError:
                    warnings.append(f"Cannot parse ground distance: '{dist_str}'")
            else:
                warnings.append("No distance provided for ground transport — CO2e not calculated")

        results.append({
            'row': i,
            'errors': errors,
            'warnings': warnings,
            'raw': dict(row),
            'parsed': {
                'activity_date': tx_date,
                'period_start': tx_date,
                'period_end': tx_date,
                'vendor': get('vendor'),
                'employee_name': get('employee_name'),
                'cost_center': get('cost_center'),
                'category': category,
                'activity_type': f"{category}_{expense_type_raw.lower().replace(' ', '_')}",
                'scope': 3,
                'origin': get('origin'),
                'destination': get('destination'),
                'cabin_class': cabin_class,
                'distance_km': distance_km,
                'distance_method': distance_method,
                'nights': nights,
                'co2e_kg': co2e_kg,
                'source_id': get('employee_id') or get('employee_name') or str(i),
            } if tx_date else None
        })

    return results
