# Sources — Real-World Format Research

For each of the three data sources: what I researched, what I learned, what the sample data represents, and what would break in a real deployment.

---

## 1. SAP — Fuel and Procurement

### What I Researched

- SAP MM module transaction codes for consumption and procurement reporting: **MM60** (material consumption analysis), **ME2M** (purchase orders by material), **MB51** (material document list), **MB52** (warehouse stocks)
- SAP IDoc documentation for MBGMCR (goods movement confirmation) and MM_MATBEL
- SAP field names for material documents: MBLNR (document number), ZEILE (line item), BUDAT (posting date), BLDAT (document date), WERKS (plant), KOSTL (cost center), MATNR (material number), MAKTX (material short text), MENGE (quantity), MEINS (base unit of measure), BWART (movement type)
- German locale field labels: SAP installations with German system language export column headers in German (Buchungsdatum, Werk, Kostenstelle, etc.)
- Movement type reference: 261/262 (production issue/reversal), 201/202 (cost center issue/reversal), 101/102 (goods receipt/reversal)

### What I Learned

The most common export path for a client who doesn't have SAP middleware is:
1. Finance/procurement analyst runs MM60 or MB51
2. Uses ALV grid's "Local File → Spreadsheet" option
3. Gets a semicolon-delimited CSV (in German locale) or Excel file

The German locale issue is real and common — Indian SAP installations often have the system language set to English but some configuration exports still use German field labels from the data dictionary.

Plant codes (WERKS) are 4-character strings like `1000`, `IN01`, `BLRW`. They mean nothing without the plant master (T001W table), which is a separate extract. Without it, we can only preserve the code and hope the client provides a lookup.

Units of measure in SAP use ISO-ish codes but with deviations: `TO` for metric tonne (not `MT`), `M3` for cubic metres, `PAL` for pallets. These are stored in the T006 and T006A tables.

### Sample Data Rationale

My sample (`sap_sample.csv`) uses:
- Semicolon delimiter and German-style decimal notation (`1.250,5` format) to test the parser's locale handling
- Real SAP movement types (261 for cost center issues, 201 for production issues)
- A mix of material descriptions that trigger different activity type classifications (DIESEL-HSD → `fuel_mobile`, NATURAL GAS → `fuel_stationary`, CHEMICALS → `procurement`)
- Plant codes `IN01` and `IN02` representing two Indian facilities
- Dates in `DD.MM.YYYY` format (German locale default)

### What Would Break in a Real Deployment

1. **Plant code lookup**: We preserve the code but can't resolve it to a facility name without T001W extract. The client would need to provide a mapping table.
2. **Material number classification**: Our keyword matching is crude. A client with 10,000+ materials needs a proper material group → emission category mapping, ideally from their material master (MARC/MARA tables, field MATKL = material group).
3. **Cross-company stock transfers**: Movement type 643 (stock transfer with delivery) looks like a goods issue but isn't consumption. We'd need the full movement type reference.
4. **Currency and price fields**: We don't capture purchase price, which is needed for Scope 3 Category 1 spend-based estimation for materials with no physical quantity (services, software).
5. **Fiscal year vs calendar year**: SAP posting periods may not align with calendar months, especially for clients on a non-April fiscal year.

---

## 2. Utility — Electricity

### What I Researched

- **BESCOM** (Bangalore Electricity Supply Company): customer portal at bescom.org offers bill download as PDF; no structured CSV export
- **MSEDCL** (Maharashtra): similar PDF-only portal
- **Tata Power**: Better portal with CSV download for large commercial accounts (HT connections)
- **Green Button / ESPI standard**: US standard for utility data sharing; not adopted by any Indian utility as of 2024
- **EDF / E.ON / Enel** (European): Most offer CSV export for business accounts
- IEA electricity emission factors by country (2023): India 0.82 kgCO₂e/kWh (CEA data), UK 0.233, US 0.386, Germany 0.385

Key complexity discovered:
- **TOD (Time of Day) tariffs**: Large industrial consumers in India are billed on TOD tariffs — different rates for peak, off-peak, and night hours. This produces multiple rows per billing period for the same meter. We exclude the demand and reactive rows and sum only active energy rows.
- **Meter multiplier**: For HT (high tension) connections, the meter may record 1/10th of actual consumption. The actual consumption is `reading × multiplier`. Portal exports sometimes include the multiplier, sometimes apply it, sometimes don't.
- **Non-calendar billing periods**: BESCOM bills on a roughly monthly cycle but the period doesn't align with calendar months (e.g. Aug 17 – Sep 16). We implemented a pro-rata day-split to allocate consumption to the correct reporting months.

### Sample Data Rationale

My sample uses:
- Semicolon delimiter (common in Indian utility exports)
- A deliberately non-calendar billing period for the Hyderabad warehouse (`17/12/2023 – 16/01/2024`) to exercise the cross-month split logic
- Multiple meters per tenant (BLR Block A, BLR Block B, HYD Warehouse, MUM Office, DEL Office) reflecting a real enterprise with multiple facilities
- HT Commercial and Industrial tariff categories

### What Would Break in a Real Deployment

1. **PDF bills**: Most Indian utilities for small/medium commercial accounts only provide PDFs. We'd need a layout-specific extractor per utility or an OCR pipeline with field extraction.
2. **Meter multiplier ambiguity**: If the export doesn't document whether the multiplier is applied, we'd be off by 10x. This is a common data quality issue.
3. **Reactive energy rows**: Some portal exports include kVArh rows interleaved with kWh rows. Our row-type filter handles common labels but not all.
4. **Interval data vs billing data**: For demand response analysis, we'd need 15-minute interval data. Portal CSVs only give billed totals.
5. **Solar/DG offsets**: Clients with rooftop solar may have net metering. The export shows net consumption (import minus export), which may be negative. We don't handle negative consumption rows.

---

## 3. Corporate Travel — Flights, Hotels, Ground

### What I Researched

- **Concur Standard Accounting Extract (SAE)**: Documented in Concur's developer portal. CSV format with fields: Employee Name, Employee ID, Report Name, Report Entry Type (AIR/HTL/CAR/TRN), Transaction Date, Vendor Name, Amount, Currency, and travel-specific fields (origin, destination, cabin class, distance).
- **Navan (TripActions)** API: GraphQL endpoint at `api.navan.com/v1/graphql`. Expenses query returns `tripType`, `origin`, `destination`, `cabinClass`. Requires OAuth 2.0 with `trips:read` scope.
- **DEFRA 2023 Greenhouse Gas Conversion Factors**: Section 6 (Business Travel). Per-passenger-km factors by mode and cabin class. Flight economy: 0.255 kgCO₂e/pkm. Business: 0.765 (3× economy, reflecting seat width and load factor). DEFRA recommends haversine distance + 8% uplift for routing inefficiency.
- **OurAirports database**: Free dataset of ~50,000 airports with IATA codes, lat/lon. The full dataset would enable distance calculation for any airport pair.
- **Hotel emission factors**: DEFRA spend-based approach: ~£34 per night maps to ~31.5 kgCO₂e/room-night. Varies significantly by region and hotel category — this is a rough proxy.

### Sample Data Rationale

My sample includes:
- A mix of domestic Indian routes (BOM-DEL, BLR-DEL) where our airport coordinate table has both endpoints → distance calculated via haversine
- An international business class flight (BLR-LHR) to exercise the cabin class multiplier (3×)
- An LHR-JFK transatlantic flight to test long-haul distance calculation
- Hotel stays with nights specified
- Car rental with distance provided
- A train journey (Indian Railways, BLR-HYD) to test the rail emission factor
- Employee IDs to represent multi-traveler scenarios with different cost centers

### What Would Break in a Real Deployment

1. **Airport code coverage**: Our coordinate table covers 20 airports. Any route with an airport not in the table gets `distance_method = 'unknown_airports'` and no CO₂e calculated. The fix is seeding OurAirports (~7,000 IATA airports).
2. **Hotel spend-based estimation**: The per-night factor is a rough global average. DEFRA provides more granular factors by star rating and region. A client staying primarily in budget hotels in India would have very different emissions than 5-star hotels in Switzerland.
3. **Train emission factors**: We use UK rail (DEFRA). Indian Railways has a different (much lower) emission factor — IR is ~95% electrified with a mix of thermal and hydro generation. A real deployment would use country-specific factors.
4. **Multi-leg itineraries**: Concur reports may have one row per flight segment (BLR → DXB → LHR = 2 rows). We'd double-count emissions without deduplication on booking reference + route.
5. **Personal car mileage claims**: Expense reports often include personal car mileage reimbursements. These appear as "Mileage" type rows with distance in miles. Our parser handles km but the miles-to-km conversion is in the code — we'd need to verify which currency/unit the Concur instance uses.
6. **Currency normalization**: Hotel amounts are in local currency. For spend-based calculation, we'd need exchange rate conversion to a reference currency (USD or GBP, depending on the emission factor source). Not implemented.
