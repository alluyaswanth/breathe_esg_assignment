# Data Model — Breathe ESG Emissions Platform

## Core Design Philosophy

Every row in `EmissionRecord` is immutable at its source values. Raw data is preserved verbatim. Normalization and calculation happen as a layer on top. Analysts edit the _interpretation_, not the original measurement. Auditors see the full chain.

---

## Entity Map

```
Tenant
  └── TenantUser (User × Tenant × Role)
  └── IngestionBatch
        └── EmissionRecord (many)
        └── ParseError (many)

EmissionFactor (global, not tenant-scoped)
UnitConversion (global lookup table)
```

---

## Multi-Tenancy

`Tenant` is the root isolation boundary. Every `EmissionRecord` and `IngestionBatch` carries a `tenant` FK. Every query in the codebase filters by tenant first. There is no cross-tenant query path in views or serializers.

`TenantUser` maps Django `User` objects to tenants with a role: `admin`, `analyst`, or `auditor`. The `get_tenant()` utility in views resolves the current user's tenant from this table.

**What we didn't implement:** JWT with tenant claims embedded (would avoid a DB lookup per request), per-tenant emission factor overrides (clients may have different grid factors for the same region), tenant-level audit configuration.

---

## Scope 1 / 2 / 3 Classification

`EmissionRecord.scope` is an integer field (1, 2, 3). `EmissionRecord.category` is a string enum (e.g. `fuel_mobile`, `electricity`, `travel_flight`) that maps to a GHG Protocol category.

Classification happens at parse time in the ingestion layer. For SAP data, material descriptions are matched against keyword patterns. For utility data, scope 2 is assumed. For travel data, scope 3 is assumed.

The `EmissionFactor` model also carries scope. There is a deliberate redundancy: `EmissionRecord.scope` and `EmissionFactor.scope` should always agree. If they don't (e.g. because a factor was manually edited), `EmissionRecord.scope` wins for reporting.

---

## Source-of-Truth Tracking

Every `EmissionRecord` links to an `IngestionBatch` via FK. The batch records:
- `source_type`: which parser was used
- `uploaded_by`: which user uploaded
- `uploaded_at`: when
- `original_filename`: the actual file name
- `file`: the uploaded file itself (stored in `/media/`)
- `processing_log`: textual log of the ingestion run

On the record itself:
- `raw_quantity`, `raw_unit`: the exact value from the source file, never modified
- `raw_source_id`: the document number, meter ID, or booking reference from the source
- `raw_description`: the material description or vendor name verbatim
- `is_edited`, `edited_by`, `edited_at`, `edit_notes`: full edit provenance
- `original_co2e_kg`: preserved if a subsequent edit changes `co2e_kg`

---

## Unit Normalization

We use canonical units:
- **Energy**: kWh
- **Mass (fuel)**: kg or litres (fuel-specific — we don't convert litres to kg, since density varies by fuel grade)
- **Distance**: km

`UnitConversion` is a global lookup table with conversion factors. The `ingestor.py` `convert_to_canonical()` function handles all SAP unit codes (L, KG, M3, TO, KWH, MWH) and converts to canonical before storing in `normalized_quantity`.

`raw_quantity` + `raw_unit` are always preserved as-is from the source.

---

## CO₂e Calculation

`co2e_kg = normalized_quantity × EmissionFactor.factor_kg_co2e_per_unit`

The `EmissionFactor` used is recorded on the `EmissionRecord` as a FK (`emission_factor_used`). If the factor is later updated (e.g. a new DEFRA vintage is released), old records preserve which factor they used.

For travel, the parser pre-calculates CO₂e using DEFRA 2023 per-passenger-km factors and cabin class multipliers. The resulting value is stored directly; no additional factor multiplication happens in the ingestor.

**Limitation**: We don't implement location-adjusted Scope 2 (market-based vs location-based method). In production, clients with renewable energy certificates (RECs/GOs) would need a market-based factor separate from the grid average.

---

## Audit Trail

The review workflow: `pending → approved / flagged / rejected → locked`

`locked` is terminal. Once `is_locked = True`, the `update()` method in the serializer raises a `ValidationError`. The view layer also checks `is_locked` before any mutation.

Lock operations record `locked_by` and `locked_at`. Approve/flag/reject operations record `reviewed_by`, `reviewed_at`, `review_notes`.

Edit operations (analyst corrects a value) record `edited_by`, `edited_at`, `edit_notes`, and preserve `original_co2e_kg`. We deliberately chose not to implement a full event-sourced history table for the prototype. In production this would be a separate `RecordAuditEvent` table with action, before/after values, user, and timestamp.

---

## Anomaly Detection

At ingest time, `detect_anomaly()` checks each record against per-activity thresholds. E.g. diesel consumption above 50,000 litres in a single row triggers a flag. Anomalous rows get `has_anomaly = True` and an `anomaly_reason` string.

The review dashboard surfaces anomalies prominently. Analysts can filter by `anomaly=true`.

**Known gap**: we don't implement time-series anomaly detection (e.g. this month's electricity is 3σ above the 6-month mean). That would require enough historical data and a scheduled job.

---

## Indexes

```python
models.Index(fields=['tenant', 'review_status'])   # filter by tenant + status (main dashboard query)
models.Index(fields=['tenant', 'scope'])            # aggregate by scope
models.Index(fields=['tenant', 'activity_date'])    # time-range queries
models.Index(fields=['batch'])                      # batch detail view
```
