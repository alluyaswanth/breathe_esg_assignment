# Tradeoffs — Three Things Deliberately Not Built

---

## 1. Async Ingestion Queue (Celery / Redis)

**What it is:** Instead of processing the uploaded file synchronously in the HTTP request, the upload endpoint would enqueue a Celery task. The frontend would poll (or receive a WebSocket push) for batch completion.

**Why it matters:** For large files (10,000+ rows from a full-year SAP export), synchronous processing would time out at the proxy or load balancer (typically 30–60 seconds). A production platform needs the ability to process large files in the background, retry on failure, and provide progress updates.

**Why I skipped it:** Adds two new services (Celery worker, Redis broker) to every deployment environment. For files under 1,000 rows (the likely prototype use case), synchronous processing takes under 2 seconds. The synchronous path is also easier to test and debug. The code is structured so that `ingest_batch()` can be trivially extracted into a Celery task — the function signature doesn't change, only how it's called.

**What I'd add with more time:** `@shared_task def ingest_batch_task(batch_id, file_content_b64, country_code)`, a polling endpoint `GET /api/batches/{id}/status/`, and a WebSocket channel via Django Channels.

---

## 2. Market-Based Scope 2 Accounting

**What it is:** GHG Protocol Scope 2 Guidance (2015) defines two methods:
- **Location-based**: uses the average grid emission factor for the region (what we implemented)
- **Market-based**: uses the contractual emission factor — zero if the client has purchased renewable energy certificates (RECs), Guarantees of Origin (GOs), or has a Power Purchase Agreement (PPA)

**Why it matters:** Clients with sustainability commitments almost always report both methods. A company that has signed a PPA for their Bangalore office has Scope 2 = 0 under the market-based method, but not under location-based. Many CDP and GRI disclosures require both.

**Why I skipped it:** Implementing market-based requires:
1. A new data model: `EnergyAttribute Certificate` linked to a meter, a date range, and a quantity
2. A matching algorithm: which kWh consumption is covered by which RECs
3. A "residual mix" factor for any consumption not covered by certificates

This is a non-trivial feature that would take another 2–3 days and requires client-specific data that the prototype doesn't have. The location-based method is correct and sufficient for a first ingestion prototype.

---

## 3. Per-Tenant Emission Factor Management

**What it is:** A UI for sustainability managers to update, version, and justify emission factors. For example: replace the default India grid factor (0.82 kgCO₂e/kWh) with a client-specific state-level factor (TNEB Tamil Nadu grid is different from BESCOM Karnataka), or update to a newer DEFRA vintage.

**Why it matters:** Emission factors are published annually (DEFRA) and updated quarterly (some regional grids). A client's reported emissions can change year-over-year purely due to factor updates, not actual consumption changes. Auditors care about which factors were used and why. The platform should let analysts override a factor with a citation and have that override propagate to unlocked records in a specified time period.

**Why I skipped it:** The admin panel (`/admin/`) gives superusers direct access to `EmissionFactor` records, which is sufficient for the prototype. The frontend UI for factor management requires: a factor table view, a form to add/edit factors with a source citation, a "recalculate affected records" action scoped to unlocked records, and version history. This is a meaningful feature unto itself — the data model supports it (every record stores a FK to the factor it used), but the UI and the recalculation logic weren't built.
