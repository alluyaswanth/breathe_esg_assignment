# Breathe ESG — Emissions Ingestion Platform

Django REST + React prototype for ingesting, normalizing, and reviewing emissions data from SAP, utility portals, and corporate travel platforms.

## Demo

**Live app**: [deployed URL]  
**Login**: `analyst` / `demo1234`  
**Admin**: `admin` / `admin1234` (also at `/admin/`)

## Architecture

```
backend/          Django REST API
  config/         Settings, URLs, WSGI
  emissions/      Core models, serializers, views
  ingestion/      Upload endpoint, parsers, ingestor
    parsers/
      sap_parser.py      SAP flat file (MM60/IDoc style)
      utility_parser.py  Utility portal CSV
      travel_parser.py   Concur/Navan CSV export

frontend/         React + Vite
  src/pages/      Dashboard, ReviewTable, Upload, Batches
  src/api.js      Axios client
```

## Local Setup

```bash
# Backend
cd backend
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # creates demo users + sample data
python manage.py runserver

# Frontend (separate terminal)
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

## Deploy to Railway

1. Push repo to GitHub
2. Create Railway project, add PostgreSQL service
3. Add backend service from `backend/` directory
4. Set environment variables (see `.env.example`)
5. Deploy — the `release` command in Procfile runs migrations and seeds demo data

## Documentation

- [MODEL.md](MODEL.md) — Data model, multi-tenancy, audit trail
- [DECISIONS.md](DECISIONS.md) — Every ambiguity resolved with reasoning
- [TRADEOFFS.md](TRADEOFFS.md) — Three things deliberately not built
- [SOURCES.md](SOURCES.md) — Real-world format research per source
