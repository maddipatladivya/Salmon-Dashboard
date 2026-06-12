# main.py
# ═══════════════════════════════════════════════════════════════
# Salmon Migration Dashboard — FastAPI Backend
#
# 4 REST endpoints:
#   GET /api/locations      → list of all dam locations
#   GET /api/river-flow     → flow data filtered by location+dates
#   GET /api/temperature    → temp data filtered by location+dates
#   GET /api/fish-passage   → fish counts filtered by location+dates
#
# How it works:
#   Browser → FastAPI → SQLite → JSON → D3.js charts
# ═══════════════════════════════════════════════════════════════

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from typing import Optional
import sqlite3
import os

from database import get_connection, DB_PATH

# Create FastAPI app 
app = FastAPI(
    title="Columbia Basin Salmon Dashboard API",
    description="River flow, water temperature, and salmon passage data",
    version="1.0.0"
)

# CORS Middleware
# Allows the frontend to call the API from the browser
# Without this the browser blocks cross-origin requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

#frontend files 
# This makes http://localhost:8000 load your dashboard
frontend_path = os.path.join(
    os.path.dirname(__file__), "..", "frontend"
)
if os.path.exists(frontend_path):
    app.mount(
        "/static",
        StaticFiles(directory=frontend_path),
        name="static"
    )

    @app.get("/")
    def serve_frontend():
        return FileResponse(
            os.path.join(frontend_path, "index.html")
        )



# ENDPOINT 1: GET /api/locations
# Returns all dam location names for the dropdown


@app.get("/api/locations")
def get_locations():
    """
    Returns all unique dam names from the database.
    Used to populate the location dropdown in the frontend.

    Example response:
    {
        "locations": [
            "Bonneville Dam",
            "Ice Harbor Dam",
            "John Day Dam",
            "Lower Granite Dam",
            "McNary Dam"
        ]
    }
    """
    if not os.path.exists(DB_PATH):
        raise HTTPException(
            status_code=503,
            detail="Database not found. Run: python database.py"
        )

    conn = get_connection()
    c    = conn.cursor()

    c.execute("""
        SELECT DISTINCT location
        FROM river_flow
        ORDER BY location
    """)

    rows      = c.fetchall()
    conn.close()
    locations = [row["location"] for row in rows]

    return {"locations": locations}



# ENDPOINT 2: GET /api/river-flow
# Returns daily river flow filtered by location + date range


@app.get("/api/river-flow")
def get_river_flow(
    location: str = Query(..., description="Dam name"),
    start:    str = Query(..., description="Start date YYYY-MM-DD"),
    end:      str = Query(..., description="End date YYYY-MM-DD")
):
    """
    Returns daily Outflow in CFS for a dam and date range.

    Why Outflow (from CBR metadata):
      Outflow = turbines + spill + fish ladders COMBINED
      = total water salmon experience swimming upstream

    Example:
      GET /api/river-flow?location=Bonneville Dam
                         &start=2023-01-01&end=2023-12-31
    """
    if start > end:
        raise HTTPException(
            status_code=400,
            detail=f"Start date ({start}) must be before end date ({end})"
        )

    conn = get_connection()
    c    = conn.cursor()

    c.execute("""
        SELECT date, flow_cfs AS value
        FROM river_flow
        WHERE location = ?
          AND date >= ?
          AND date <= ?
        ORDER BY date ASC
    """, (location, start, end))

    rows = c.fetchall()
    conn.close()

    if not rows:
        return {
            "location": location,
            "unit": "CFS",
            "note": "No flow data found for this location and date range.",
            "data": []
        }

    data = [
        {"date": row["date"], "value": round(row["value"], 1)}
        for row in rows
    ]

    return {
        "location": location,
        "start":    start,
        "end":      end,
        "unit":     "CFS",
        "count":    len(data),
        "data":     data
    }


# 
# ENDPOINT 3: GET /api/temperature
# Returns daily water temperature filtered by location + dates


@app.get("/api/temperature")
def get_temperature(
    location: str = Query(..., description="Dam name"),
    start:    str = Query(..., description="Start date YYYY-MM-DD"),
    end:      str = Query(..., description="End date YYYY-MM-DD")
):
    """
    Returns daily water temperature in Celsius.

    Critical threshold: 20°C is lethal for adult Chinook.
    Frontend draws a red dashed line at 20°C.

    """
    if start > end:
        raise HTTPException(
            status_code=400,
            detail=f"Start date ({start}) must be before end date ({end})"
        )

    conn = get_connection()
    c    = conn.cursor()

    c.execute("""
        SELECT date, temp_celsius AS value
        FROM water_temperature
        WHERE location = ?
          AND date >= ?
          AND date <= ?
        ORDER BY date ASC
    """, (location, start, end))

    rows = c.fetchall()
    conn.close()

    if not rows:
        return {
            "location": location,
            "unit":     "Celsius",
            "critical_threshold_celsius": 20.0,
            "note": (
                "No temperature data found. "
                "Sensors are only active April-October."
            ),
            "data": []
        }

    data = [
        {"date": row["date"], "value": round(row["value"], 2)}
        for row in rows
    ]

    # Count days above critical threshold — useful for managers
    days_above = sum(1 for d in data if d["value"] >= 20.0)

    return {
        "location":                   location,
        "start":                      start,
        "end":                        end,
        "unit":                       "Celsius",
        "critical_threshold_celsius": 20.0,
        "days_above_threshold":       days_above,
        "count":                      len(data),
        "data":                       data
    }


# ENDPOINT 4: GET /api/fish-passage
# Returns daily fish passage counts by location + date + species
# 

@app.get("/api/fish-passage")
def get_fish_passage(
    location: str           = Query(...,  description="Dam name"),
    start:    str           = Query(...,  description="Start date YYYY-MM-DD"),
    end:      str           = Query(...,  description="End date YYYY-MM-DD"),
    species:  Optional[str] = Query(None, description="Species filter (optional)")
):
    """
    Returns daily fish passage counts from DART.

    4 species tracked:
      Chinook Spring, Chinook Fall, Steelhead, Sockeye

    Species param is optional — omit for all 4 species.
    """
    if start > end:
        raise HTTPException(
            status_code=400,
            detail=f"Start date ({start}) must be before end date ({end})"
        )

    valid_species = [
        "Chinook Spring", "Chinook Fall",
        "Steelhead", "Sockeye"
    ]

    if species and species not in valid_species:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Species '{species}' not recognized. "
                f"Valid options: {', '.join(valid_species)}"
            )
        )

    conn = get_connection()
    c    = conn.cursor()

    if species:
        c.execute("""
            SELECT date, species, count
            FROM fish_passage
            WHERE location = ?
              AND date >= ?
              AND date <= ?
              AND species = ?
            ORDER BY date ASC, species ASC
        """, (location, start, end, species))
    else:
        c.execute("""
            SELECT date, species, count
            FROM fish_passage
            WHERE location = ?
              AND date >= ?
              AND date <= ?
            ORDER BY date ASC, species ASC
        """, (location, start, end))

    rows = c.fetchall()
    conn.close()

    if not rows:
        return {
            "location":      location,
            "species_filter": species or "all",
            "note": "No fish passage data found.",
            "data": []
        }

    data = [
        {
            "date":    row["date"],
            "species": row["species"],
            "count":   row["count"]
        }
        for row in rows
    ]

    # Total per species — useful summary for resource managers
    species_totals = {}
    for row in data:
        species_totals[row["species"]] = (
            species_totals.get(row["species"], 0) + row["count"]
        )

    return {
        "location":       location,
        "start":          start,
        "end":            end,
        "species_filter": species or "all",
        "species_totals": species_totals,
        "count":          len(data),
        "data":           data
    }


#Run server

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )