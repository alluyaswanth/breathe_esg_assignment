"""
Seed command: creates demo tenant, users, and sample emission records.
Run: python manage.py seed_demo
"""
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token
from emissions.models import Tenant, TenantUser, IngestionBatch, EmissionRecord, EmissionFactor
from ingestion.ingestor import ingest_batch
from datetime import date
from decimal import Decimal
import io


SAP_SAMPLE = """Posting Date;Plant;Cost Center;Material;Material Description;Quantity;Unit;Movement Type;PO Number
01.01.2024;IN01;CC-OPS;DIESEL-HSD;High Speed Diesel (HSD);1250,5;L;261;PO-2024-001
05.01.2024;IN01;CC-OPS;DIESEL-HSD;High Speed Diesel (HSD);980,0;L;261;PO-2024-001
10.01.2024;IN02;CC-MFG;NATURAL GAS;Natural Gas Supply;4500,0;M3;261;PO-2024-003
15.01.2024;IN01;CC-OPS;DIESEL-HSD;High Speed Diesel (HSD);1100,0;L;261;PO-2024-001
20.01.2024;IN02;CC-MFG;DIESEL-HSD;High Speed Diesel (HSD) - DG Set;750,0;L;201;
25.01.2024;IN01;CC-ADMIN;CHEMICALS;Industrial Cleaning Chemicals;200,0;KG;101;PO-2024-007
28.01.2024;IN02;CC-MFG;NATURAL GAS;Natural Gas Supply;3800,0;M3;261;PO-2024-003
01.02.2024;IN01;CC-OPS;DIESEL-HSD;High Speed Diesel (HSD);1350,0;L;261;PO-2024-008
05.02.2024;IN02;CC-MFG;DIESEL-HSD;High Speed Diesel (HSD) - DG Set;900,0;L;201;
10.02.2024;IN01;CC-OPS;PETROL;Unleaded Petrol - Company Vehicles;450,0;L;261;PO-2024-009
"""

UTILITY_SAMPLE = """Account Number;Meter No;Site Name;From Date;To Date;Units Consumed;Unit;Tariff
ACC-001;MTR-BLR-001;Bangalore Office - Block A;01/01/2024;31/01/2024;45200;kWh;HT Commercial
ACC-001;MTR-BLR-002;Bangalore Office - Block B;01/01/2024;31/01/2024;18700;kWh;HT Commercial
ACC-002;MTR-HYD-001;Hyderabad Warehouse;17/12/2023;16/01/2024;32400;kWh;Industrial
ACC-003;MTR-MUM-001;Mumbai Office;01/01/2024;31/01/2024;28100;kWh;HT Commercial
ACC-001;MTR-BLR-001;Bangalore Office - Block A;01/02/2024;29/02/2024;43800;kWh;HT Commercial
ACC-001;MTR-BLR-002;Bangalore Office - Block B;01/02/2024;29/02/2024;17900;kWh;HT Commercial
ACC-002;MTR-HYD-001;Hyderabad Warehouse;17/01/2024;15/02/2024;31200;kWh;Industrial
ACC-004;MTR-DEL-001;Delhi Office;01/01/2024;31/01/2024;22500;kWh;HT Commercial
"""

TRAVEL_SAMPLE = """Employee Name,Employee ID,Transaction Date,Expense Type,Vendor Name,Origin,Destination,Class of Service,Distance (km),Nights,Amount,Currency,Cost Center
Amit Sharma,EMP001,2024-01-05,AIRFARE,IndiGo,BOM,DEL,Economy,,,,INR,CC-SALES
Priya Nair,EMP002,2024-01-08,AIRFARE,Air India,BLR,LHR,Business,,,,INR,CC-EXEC
Rahul Verma,EMP003,2024-01-10,HOTEL,Marriott Bangalore,,,,,3,15000,INR,CC-SALES
Amit Sharma,EMP001,2024-01-11,AIRFARE,IndiGo,DEL,BOM,Economy,,,,INR,CC-SALES
Sunita Patel,EMP004,2024-01-15,CAR RENTAL,Zoomcar,,,,180,,3200,INR,CC-OPS
Rahul Verma,EMP003,2024-01-20,AIRFARE,Vistara,BLR,DEL,Economy,,,,INR,CC-SALES
Priya Nair,EMP002,2024-01-22,AIRFARE,British Airways,LHR,JFK,Business,,,,USD,CC-EXEC
Kiran Kumar,EMP005,2024-01-25,TRAIN,Indian Railways,BLR,HYD,,435,,800,INR,CC-MFG
Amit Sharma,EMP001,2024-02-03,AIRFARE,IndiGo,BOM,DEL,Economy,,,,INR,CC-SALES
Sunita Patel,EMP004,2024-02-05,HOTEL,Hyatt Hyderabad,,,,,2,12000,INR,CC-OPS
"""


class Command(BaseCommand):
    help = 'Seed demo data: tenant, users, and sample emission records'

    def handle(self, *args, **kwargs):
        self.stdout.write('Seeding demo data...')

        # Tenant
        tenant, _ = Tenant.objects.get_or_create(
            slug='acme-corp',
            defaults={'name': 'Acme Industries Ltd.'}
        )

        # Users
        analyst, _ = User.objects.get_or_create(
            username='analyst',
            defaults={
                'first_name': 'Arjun',
                'last_name': 'Mehta',
                'email': 'analyst@acme.com',
                'is_staff': False,
            }
        )
        analyst.set_password('demo1234')
        analyst.save()
        Token.objects.get_or_create(user=analyst)
        TenantUser.objects.get_or_create(user=analyst, tenant=tenant, defaults={'role': 'analyst'})

        admin_user, _ = User.objects.get_or_create(
            username='admin',
            defaults={
                'first_name': 'Anya',
                'last_name': 'Singh',
                'email': 'admin@acme.com',
                'is_staff': True,
                'is_superuser': True,
            }
        )
        admin_user.set_password('admin1234')
        admin_user.save()
        Token.objects.get_or_create(user=admin_user)
        TenantUser.objects.get_or_create(user=admin_user, tenant=tenant, defaults={'role': 'admin'})

        # Ingest sample batches
        sources = [
            ('sap_idoc', 'sap_sample.csv', SAP_SAMPLE.encode()),
            ('utility_csv', 'utility_sample.csv', UTILITY_SAMPLE.encode()),
            ('travel_csv', 'travel_sample.csv', TRAVEL_SAMPLE.encode()),
        ]

        for source_type, filename, content in sources:
            if IngestionBatch.objects.filter(tenant=tenant, source_type=source_type).exists():
                self.stdout.write(f'  Skipping {source_type} — already exists')
                continue
            batch = IngestionBatch.objects.create(
                tenant=tenant,
                source_type=source_type,
                uploaded_by=analyst,
                original_filename=filename,
            )
            result = ingest_batch(batch, content)
            self.stdout.write(f'  {source_type}: {result["created"]} records created, {result["failed"]} failed')

        self.stdout.write(self.style.SUCCESS('\nDemo data seeded!'))
        self.stdout.write('  Login: analyst / demo1234')
        self.stdout.write('  Login: admin / admin1234')
