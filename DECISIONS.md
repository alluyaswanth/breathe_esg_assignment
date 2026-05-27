# Decisions — Breathe ESG Prototype

Every significant ambiguity I resolved, the choice made, and the reasoning.

---

## SAP Source: Format Choice

**Ambiguity:** SAP exposes data via IDoc flat files, OData services, BAPIs, RFC calls, and ALV grid exports. Which one?

**Decision:** CSV flat file export (MM60 / ME2N style), semicolon-delimited.

**Reasoning:**
- IDoc full-format is used for system-to-system EDI. Clients don't have a middleware layer to emit IDocs to us — that would require an SAP ALE/PI/CPI setup.
- OData is available on SAP S/4HANA Cloud but most mid-size enterprises are on ECC 6.0 or older, where enabling OData for external consumption requires Basis team involvement and IT approval — a 3–6 month engagement.
- BAPIs/RFCs require direct RFC connectivity, which enterprises block at their firewall.
- The ALV grid export to CSV (or the `List → Export → Local File` flow in MM60/ME2N) is the path a sustainability lead or procurement analyst actually takes. It requires no IT involvement, works in every SAP version, and produces a file they can email or upload.

**What I'd ask the PM:** Does the client have SAP Integration Suite (formerly CPI/PI) already in use? If yes, an OData connector is worth building. If they're on BTP, the SAP Datasphere connector is another option. For the prototype, flat file is the right default.

---

## SAP Scope: Movement Types and Materials

**Decision:** We handle goods issue movement types (261, 201) for fuel and procurement, and skip reversal types (262, 202). We ignore goods receipts (101) for carbon purposes — procurement emissions are computed at goods issue.

**Reasoning:** GHG Protocol Scope 3, Category 1 (Purchased Goods and Services) is computed on actual consumption, not purchasing. Using goods receipt would double-count with goods issues if the same material is received and then issued in the same period.

**What I ignored:** Purchase orders (ME2M), service entry sheets, asset procurement. These are legitimate Scope 3 sources but require different material master data and would complicate the prototype.

---

## Utility Source: Portal CSV over PDF

**Ambiguity:** Utility data comes as PDF bills, portal CSV exports, or (rarely) APIs.

**Decision:** Portal CSV export.

**Reasoning:**
- PDF bills require OCR or layout parsing. BESCOM, MSEDCL, and Tata Power all use different PDF layouts. A production-grade PDF parser for utility bills is a significant engineering investment (pdfplumber can extract text but not structured tables reliably). Accuracy matters because a parsing error directly affects reported emissions.
- Green Button / ESPI is the standard for utility data APIs in the US, but no major Indian utility (which is the primary market given this is a Bangalore company) supports it.
- The portal CSV is already what facilities teams use for their own tracking. It's a format they understand, can validate, and will push back on if the ingestion produces wrong numbers.

**Known limitation:** The portal CSV format is not standardized — different utilities use different column names. We handle the common variants with a column alias map. A real deployment would maintain a per-utility adapter registry.

---

## Travel Source: Concur Standard Accounting Extract over API

**Decision:** CSV export (Concur SAE format / Navan expense export), not API.

**Reasoning:**
- Concur OAuth requires: an application registered in Concur's developer portal, client credentials approved by the client's Concur admin, and each traveler's consent for expense data sharing. This is a multi-week IT and procurement process.
- The CSV export is already used by finance teams for month-end reconciliation. The sustainability lead can request it from the finance system admin without IT involvement.
- Navan exposes a GraphQL API with similar friction.

**What I'd ask the PM:** Is the client's Concur instance in the US or EU data region? (Different OAuth endpoints.) Do they already have any third-party connectors approved? If there's an existing API integration pattern we can follow, the API route is better for automation.

---

## Distance Estimation for Flights

**Decision:** Use a pre-seeded airport coordinate table + great-circle distance + 8% route-actual uplift (per DEFRA methodology).

**Reasoning:** Concur sometimes provides distance directly, but often only provides origin/destination city or airport code. The DEFRA 2023 guidance recommends the Haversine formula with 8% uplift for indirect routing. We don't call an external geo API because (a) it adds latency, (b) requires an API key the prototype doesn't have, and (c) the great-circle approximation is accurate enough for carbon accounting purposes (error < 5% for most routes).

**Known gap:** Our airport coordinate table covers ~20 airports. A real deployment would seed the full OurAirports dataset (~7,000 airports).

---

## Ingestion: Synchronous vs Async

**Decision:** Synchronous ingestion (process file in the request/response cycle).

**Reasoning:** For a prototype with files up to 10MB and ~1,000 rows, synchronous processing takes under 2 seconds. An async queue (Celery + Redis) adds operational complexity (two more services to deploy, monitor, and debug) that isn't justified at this scale.

**What I'd build next:** A Celery task for `ingest_batch()`, a `batch.status = 'processing'` endpoint that the frontend polls, and a WebSocket notification when the batch completes. This is in TRADEOFFS.md.

---

## Multi-Tenancy: DB-level vs Application-level Isolation

**Decision:** Application-level isolation via `tenant` FK on every table, enforced in every view's `get_queryset()`.

**Reasoning:** Row-level security (Postgres RLS policies) provides stronger guarantees but is harder to introspect, test, and debug. Schema-per-tenant provides complete isolation but makes migrations complex. Application-level with a consistent `filter(tenant=tenant)` pattern is the industry standard for SaaS with medium security requirements and is what tools like Wagtail and many Django-based SaaS platforms use.

**Risk:** A missing `filter(tenant=tenant)` in a view would leak cross-tenant data. In production this would be caught by a middleware that enforces tenant-scoping on all DB queries (django-tenant-schemas or a custom middleware that overrides `QuerySet.filter()`).

---

## CO₂e Calculation: at Ingest vs on Read

**Decision:** Calculate at ingest time, store `co2e_kg` on the record.

**Reasoning:** Calculation-on-read would mean changing an emission factor retroactively updates all historical records instantly. While that sounds good, it violates audit integrity — a locked record's emissions should reflect the factor that was current when it was locked. Storing `co2e_kg` plus a FK to `EmissionFactor` at ingest time preserves the factor vintage.

**Tradeoff:** If an emission factor is updated, historical unlocked records don't automatically recalculate. A "recalculate" action on unlocked records in a batch would be needed. Not built in this prototype.
