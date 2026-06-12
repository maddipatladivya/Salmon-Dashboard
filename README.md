# Columbia Basin Salmon Dashboard

An interactive data visualization dashboard for monitoring salmon migration conditions on the Columbia River system. Built using real data from DART Columbia Basin Research's own public database at [cbr.washington.edu/dart](https://www.cbr.washington.edu/dart).

---

## What It Does

The dashboard displays three metrics simultaneously for any of the five major Columbia River dams:

- **Adult Salmon Passage** — daily fish counts for Spring Chinook, Fall Chinook, Steelhead, and Sockeye
- **Water Temperature** — daily average °C with a 20°C critical threshold line (lethal for adult Chinook)
- **River Flow (Outflow)** — daily average outflow in CFS (turbines + spill + fish ladders combined)

Users select a dam location and date range all three charts update instantly.

---

## Why This Exists

This dashboard shows all three metrics simultaneously for the same location and date range enabling resource managers, tribal fisheries coordinators, and dam operators to explore conditions interactively without submitting a new request for every query.

---

## Data Sources

All data comes from DART Columbia Basin Research's own public database.

| Data | DART Endpoint | Details |
|------|--------------|---------|
| Fish passage counts | `adult_daily` | Columns: Chin, JChin, Stlhd, Sock |
| Water temperature | `adult_daily` | Column: TempC (fish ladder temperature) |
| River flow | `river_graph_text` | Column: Outflow (kcfs) × 1000 = CFS |

**5 dams monitored:** Bonneville (BON), McNary (MCN), John Day (JDA), Ice Harbor (IHR), Lower Granite (LWG)

**3 years of data:** 2023, 2024, 2025

**25,775 total records** across 3 SQLite tables

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Data storage | SQLite — 3 indexed tables |
| Backend API | Python + FastAPI — 4 REST endpoints |
| Frontend | D3.js  — interactive SVG charts |
| Language | Python (backend), JavaScript (frontend) |
| Version control | Git + GitHub |

---


Expected output:
```
Salmon Dashboard — Database Setup
Tables created
📂Loading from local CSV files...
Bonneville Dam (BON)
   2023... fish=1460 temp=210 flow=365
   ...
Database complete: salmon_data.db
   Fish passage : 17,564 records
   Temperature  : 2,733 records
   Flow         : 5,478 records
   Total        : 25,775 records
```

### Start the API server

```
python main.py
```

Server starts at `http://localhost:8000`

### Open the dashboard

Open your browser and go to:

```
http://localhost:8000
```

---

## API Endpoints

FastAPI auto-generates interactive documentation at:

```
http://localhost:8000/docs
```

| Endpoint | Parameters | Returns |
|----------|-----------|---------|
| `GET /api/locations` | none | List of 5 dam names |
| `GET /api/river-flow` | location, start, end | Daily outflow in CFS |
| `GET /api/temperature` | location, start, end | Daily temperature in °C |
| `GET /api/fish-passage` | location, start, end, species (optional) | Daily fish counts |

**Example request:**
```
GET /api/river-flow?location=Bonneville Dam&start=2023-04-01&end=2023-09-30
```

**Example response:**
```json
{
  "location": "Bonneville Dam",
  "unit": "CFS",
  "count": 183,
  "data": [
    { "date": "2023-04-01", "value": 285432.0 },
    { "date": "2023-04-02", "value": 291847.0 }
  ]
}
```

---

## ADA Accessibility

The dashboard is built to meet:

- **Color + line style** differentiation for species — colorblind users distinguish by dash pattern
- **ARIA labels** on all SVG charts — updated dynamically on filter change
- **Native HTML controls** — keyboard accessible by default
- **Visible focus indicators** — never removed without replacement
- **Data table alternatives** — below every chart for screen reader users
- **Specific error messages** — ADA-compliant form validation
- **20°C threshold** labeled in text — not color alone

---

## Data Citation

Columbia River DART, Columbia Basin Research, University of Washington. (2025). Adult Passage Daily Counts and River Environment Data. Available from https://www.cbr.washington.edu/dart

---
