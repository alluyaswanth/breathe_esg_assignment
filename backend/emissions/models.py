from django.db import models
from django.contrib.auth.models import User
import uuid


class Tenant(models.Model):
    """
    Multi-tenant root. Every data row belongs to a tenant.
    Tenants are isolated — no cross-tenant queries should ever be made
    without explicitly filtering by tenant.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class TenantUser(models.Model):
    """Maps Django users to tenants with a role."""
    ROLE_CHOICES = [
        ('admin', 'Admin'),
        ('analyst', 'Analyst'),
        ('auditor', 'Auditor'),  # read-only, post-lock
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='tenant_memberships')
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name='members')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='analyst')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'tenant')


class IngestionBatch(models.Model):
    """
    A single upload/pull event. Tracks: who ingested, from what source,
    when, what file (if any), and the outcome.
    This is the provenance anchor — every EmissionRecord points back here.
    """
    SOURCE_TYPE_CHOICES = [
        ('sap_idoc', 'SAP IDoc Flat File'),
        ('utility_csv', 'Utility Portal CSV'),
        ('travel_csv', 'Corporate Travel CSV'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('partial', 'Partial — some rows failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name='batches')
    source_type = models.CharField(max_length=30, choices=SOURCE_TYPE_CHOICES)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    original_filename = models.CharField(max_length=500, blank=True)
    file = models.FileField(upload_to='uploads/%Y/%m/', null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    row_count_raw = models.IntegerField(default=0)
    row_count_success = models.IntegerField(default=0)
    row_count_failed = models.IntegerField(default=0)
    error_summary = models.JSONField(default=dict, blank=True)
    processing_log = models.TextField(blank=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"{self.tenant.slug} | {self.source_type} | {self.uploaded_at:%Y-%m-%d}"


class UnitConversion(models.Model):
    """
    Lookup table for unit normalization.
    All quantities are stored in canonical units (kWh for energy, kg for mass, km for distance).
    This table stores the factor to multiply raw values by to get canonical units.
    """
    from_unit = models.CharField(max_length=50)
    to_unit = models.CharField(max_length=50)
    factor = models.DecimalField(max_digits=20, decimal_places=10)
    notes = models.TextField(blank=True)

    class Meta:
        unique_together = ('from_unit', 'to_unit')

    def __str__(self):
        return f"{self.from_unit} → {self.to_unit} (×{self.factor})"


class EmissionFactor(models.Model):
    """
    kgCO2e per canonical unit for a given activity type.
    Source and vintage tracked for auditability.
    We use GHG Protocol / DEFRA factors.
    """
    SCOPE_CHOICES = [
        (1, 'Scope 1 — Direct'),
        (2, 'Scope 2 — Indirect (Energy)'),
        (3, 'Scope 3 — Value Chain'),
    ]
    activity_type = models.CharField(max_length=100)  # e.g. 'diesel', 'grid_electricity_IN', 'flight_economy'
    scope = models.IntegerField(choices=SCOPE_CHOICES)
    factor_kg_co2e_per_unit = models.DecimalField(max_digits=20, decimal_places=6)
    canonical_unit = models.CharField(max_length=50)  # unit the factor applies to
    source = models.CharField(max_length=200, blank=True)  # e.g. 'DEFRA 2023'
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)
    region = models.CharField(max_length=50, blank=True)  # ISO country/region code

    def __str__(self):
        return f"{self.activity_type} | Scope {self.scope} | {self.factor_kg_co2e_per_unit} kgCO2e/{self.canonical_unit}"


class EmissionRecord(models.Model):
    """
    The central fact table. One row = one normalized emission event.

    Design decisions:
    - raw_* fields preserve the original source values verbatim (source of truth)
    - normalized_* fields hold the canonical values after unit conversion
    - co2e_kg is calculated at ingest time using EmissionFactor
    - edit tracking: edited_by/edited_at/edit_notes capture analyst corrections
    - review_status drives the analyst workflow: pending → approved / flagged → locked
    - locked rows cannot be edited; they represent the audit-ready state
    """
    SCOPE_CHOICES = [
        (1, 'Scope 1'),
        (2, 'Scope 2'),
        (3, 'Scope 3'),
    ]
    REVIEW_STATUS_CHOICES = [
        ('pending', 'Pending Review'),
        ('approved', 'Approved'),
        ('flagged', 'Flagged — Needs Attention'),
        ('rejected', 'Rejected'),
        ('locked', 'Locked for Audit'),
    ]
    CATEGORY_CHOICES = [
        # Scope 1
        ('fuel_stationary', 'Fuel — Stationary Combustion'),
        ('fuel_mobile', 'Fuel — Mobile Combustion'),
        # Scope 2
        ('electricity', 'Purchased Electricity'),
        # Scope 3
        ('travel_flight', 'Business Travel — Flight'),
        ('travel_hotel', 'Business Travel — Hotel'),
        ('travel_ground', 'Business Travel — Ground Transport'),
        ('procurement', 'Purchased Goods & Services'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name='emission_records')
    batch = models.ForeignKey(IngestionBatch, on_delete=models.CASCADE, related_name='records')

    # Classification
    scope = models.IntegerField(choices=SCOPE_CHOICES)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES)
    activity_type = models.CharField(max_length=100)  # FK-like to EmissionFactor

    # Temporal
    activity_date = models.DateField()
    reporting_period_start = models.DateField()
    reporting_period_end = models.DateField()

    # Organizational context
    facility_code = models.CharField(max_length=100, blank=True)  # SAP plant code, site name, etc.
    facility_name = models.CharField(max_length=255, blank=True)
    cost_center = models.CharField(max_length=100, blank=True)
    country_code = models.CharField(max_length=5, blank=True)

    # Raw source values — never modified after ingest
    raw_quantity = models.DecimalField(max_digits=20, decimal_places=4, null=True)
    raw_unit = models.CharField(max_length=50, blank=True)
    raw_description = models.CharField(max_length=500, blank=True)
    raw_source_id = models.CharField(max_length=200, blank=True)  # doc number, meter ID, booking ref

    # Normalized values (canonical units)
    normalized_quantity = models.DecimalField(max_digits=20, decimal_places=4, null=True)
    normalized_unit = models.CharField(max_length=50, blank=True)

    # Calculated emissions
    co2e_kg = models.DecimalField(max_digits=20, decimal_places=4, null=True)
    emission_factor_used = models.ForeignKey(
        EmissionFactor, on_delete=models.SET_NULL, null=True, blank=True
    )

    # Flags & anomaly detection
    has_anomaly = models.BooleanField(default=False)
    anomaly_reason = models.CharField(max_length=500, blank=True)

    # Review workflow
    review_status = models.CharField(max_length=20, choices=REVIEW_STATUS_CHOICES, default='pending')
    reviewed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_records'
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)

    # Audit trail — edit tracking
    is_edited = models.BooleanField(default=False)
    edited_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='edited_records'
    )
    edited_at = models.DateTimeField(null=True, blank=True)
    edit_notes = models.TextField(blank=True)
    original_co2e_kg = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)

    # Lock — once locked, no further edits
    is_locked = models.BooleanField(default=False)
    locked_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='locked_records'
    )
    locked_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-activity_date', '-created_at']
        indexes = [
            models.Index(fields=['tenant', 'review_status']),
            models.Index(fields=['tenant', 'scope']),
            models.Index(fields=['tenant', 'activity_date']),
            models.Index(fields=['batch']),
        ]

    def __str__(self):
        return f"{self.tenant.slug} | {self.category} | {self.activity_date} | {self.co2e_kg} kgCO2e"


class ParseError(models.Model):
    """
    Rows that failed to parse or normalize. Stored for analyst review.
    Linked to a batch; no EmissionRecord is created for these.
    """
    batch = models.ForeignKey(IngestionBatch, on_delete=models.CASCADE, related_name='parse_errors')
    row_number = models.IntegerField()
    raw_row = models.JSONField()  # the raw dict from the source file
    error_type = models.CharField(max_length=100)
    error_detail = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['batch', 'row_number']
