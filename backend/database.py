
# Salmon Migration Dashboard — Database Setup
#
# Loads data from locally downloaded DART CSV files:
#
#   data/passage/BON_2023.csv  → fish passage + temperature
#   data/flow/BON_2023.csv     → river outflow
#
#.  CSV formats:
#
#   Passage CSV:
#     Columns: Project,Date,Chinook Run,Chin,JChin,Stlhd,
#              WStlhd,Sock,Coho,JCoho,Shad,LmpryDay,
#              LmpryNight,BTrout,Chum,Pink,TempC
#     Date:    YYYY-MM-DD
#     Sep:     comma
#
#   Flow CSV:
#     Columns: mm/dd, 2023:BON:outflow (kcfs)
#     Date:    MM/DD (no year — we add from filename)
#     Sep:     comma
#     Unit:    kcfs × 1000 = CFS
# ═══════════════════════════════════════════════════════════════

import sqlite3
import pandas as pd
import os

DB_PATH      = "salmon_data.db"
PASSAGE_DIR  = "data/passage"
FLOW_DIR     = "data/flow"

LOCATIONS = {
    "Bonneville Dam":    "BON",
    "McNary Dam":        "MCN",
    "John Day Dam":      "JDA",
    "Ice Harbor Dam":    "IHR",
    "Lower Granite Dam": "LWG",
}

YEARS = [2023, 2024, 2025]

# column names from  CSV
SPECIES_MAP = {
    "Chinook Spring": "Chin",
    "Chinook Fall":   "JChin",
    "Steelhead":      "Stlhd",
    "Sockeye":        "Sock",
}

# database setup

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def create_tables():
    conn = get_connection()
    c = conn.cursor()

    #River flow table
    c.execute("""
        CREATE TABLE IF NOT EXISTS river_flow (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            location TEXT NOT NULL,
            flow_cfs REAL NOT NULL
        )
    """)

    #Water temperature table
    c.execute("""
        CREATE TABLE IF NOT EXISTS water_temperature(
            id  INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            location TEXT NOT NULL,
            temp_celsius REAL NOT NULL 
        )
    """)
    #FISH PASSAGE
    c.execute("""
        CREATE TABLE IF NOT EXISTS fish_passage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            location TEXT NOT NULL,
            species TEXT NOT NULL,
            count INTEGER NOT NULL
        )
    """)

    c.execute("CREATE INDEX IF NOT EXISTS idx_flow_loc_date ON river_flow(location, date)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_temp_loc_date ON water_temperature(location, date)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_fish_loc_date ON fish_passage(location, date)")

    conn.commit()
    conn.close()
    print("Tables created")


#load temp and passage

def load_passage(conn, location_name, dart_code, year):
    filepath = os.path.join(PASSAGE_DIR, f"{dart_code}_{year}.csv")

    if not os.path.exists(filepath):
        print(f"   Missing: {filepath}")
        return 0, 0

    try:
        # Strip footer — everything from "Notes:" onwards
        with open(filepath, "r", encoding="utf-8") as f:
            raw = f.read()
        if "Notes:" in raw:
            raw = raw[:raw.index("Notes:")]

        df = pd.read_csv(
            pd.io.common.StringIO(raw.strip()),
            sep=",",
            dtype=str,
            on_bad_lines="skip"
        )

        if df.empty:
            return 0, 0

        # Strip whitespace from column names
        df.columns = [str(c).strip() for c in df.columns]

        c = conn.cursor()
        fish_count = 0
        temp_count = 0

        for _, row in df.iterrows():

            # Date
            try:
                date = str(row["Date"]).strip()
                # Must be YYYY-MM-DD format
                if len(date) != 10 or date[4] != "-":
                    continue
            except (KeyError, Exception):
                continue

            # Fish passage count
            for our_name, dart_col in SPECIES_MAP.items():
                try:
                    raw_val = str(row.get(dart_col, "")).strip()
                    if raw_val in ("", "nan", " "):
                        count = 0
                    else:
                        count = int(float(raw_val))
                        if count < 0:
                            count = 0
                except (ValueError, TypeError):
                    count = 0

                c.execute(
                    "INSERT INTO fish_passage "
                    "(date, location, species, count) "
                    "VALUES (?, ?, ?, ?)",
                    (date, location_name, our_name, count)
                )
                fish_count += 1

            # Temperature
            try:
                raw_temp = str(row.get("TempC", "")).strip()
                if raw_temp not in ("", "nan", " "):
                    temp_val = float(raw_temp)
                    if 0.0 < temp_val < 35.0:
                        c.execute(
                            "INSERT INTO water_temperature "
                            "(date, location, temp_celsius) "
                            "VALUES (?, ?, ?)",
                            (date, location_name, round(temp_val, 2))
                        )
                        temp_count += 1
            except (ValueError, TypeError):
                pass

        return fish_count, temp_count

    except Exception as e:
        print(f"    Error reading {filepath}: {e}")
        return 0, 0


#load flow
def load_flow(conn, location_name, dart_code, year):
    filepath = os.path.join(FLOW_DIR, f"{dart_code}_{year}.csv")

    if not os.path.exists(filepath):
        print(f"      Missing: {filepath}")
        return 0

    try:
        # Strip footer if present
        with open(filepath, "r", encoding="utf-8") as f:
            raw = f.read()
        if "Notes:" in raw:
            raw = raw[:raw.index("Notes:")]

        df = pd.read_csv(
            pd.io.common.StringIO(raw.strip()),
            sep=",",
            dtype=str,
            on_bad_lines="skip"
        )

        if df.empty:
            return 0

        # Strip column names
        df.columns = [str(c).strip() for c in df.columns]

        # First column is date (mm/dd)
        # Second column is outflow — name varies by year/dam
        date_col   = df.columns[0]   # "mm/dd"
        outflow_col = df.columns[1]  # "2023:BON:outflow (kcfs)"

        c = conn.cursor()
        flow_count = 0

        for _, row in df.iterrows():
            try:
                # Date is MM/DD — convert to YYYY-MM-DD
                raw_date = str(row[date_col]).strip()
                if not raw_date or raw_date == "nan":
                    continue

                # Parse MM/DD and add year
                parts = raw_date.split("/")
                if len(parts) != 2:
                    continue

                month = int(parts[0])
                day   = int(parts[1])
                date  = f"{year}-{month:02d}-{day:02d}"

                # Outflow value
                raw_val = str(row[outflow_col]).strip()
                if raw_val in ("", "nan", " "):
                    continue

                flow_kcfs = float(raw_val)
                if flow_kcfs <= 0:
                    continue

                # Convert KCFS → CFS
                flow_cfs = round(flow_kcfs * 1000, 1)

                c.execute(
                    "INSERT INTO river_flow "
                    "(date, location, flow_cfs) "
                    "VALUES (?, ?, ?)",
                    (date, location_name, flow_cfs)
                )
                flow_count += 1

            except (ValueError, TypeError):
                continue

        return flow_count

    except Exception as e:
        print(f" Error reading {filepath}: {e}")
        return 0


#load data

def load_data():
    conn = get_connection()

    print(f"\n Loading from local CSV files: {YEARS}")
    

    grand_fish=0
    grand_temp=0
    grand_flow=0

    for location_name, dart_code in LOCATIONS.items():
        print(f"\n {location_name} ({dart_code})")

        dam_fish=0
        dam_temp=0
        dam_flow=0

        for year in YEARS:
            print(f"   {year}... ", end="", flush=True)

            fish, temp=load_passage(conn, location_name, dart_code, year)
            flow=load_flow(conn, location_name, dart_code, year)

            conn.commit()

            print(f"fish={fish} temp={temp} flow={flow}")

            dam_fish += fish
            dam_temp += temp
            dam_flow += flow

        print(f"   Fish: {dam_fish:,}")
        print(f"   Temp: {dam_temp:,}")
        print(f"   Flow: {dam_flow:,}")

        grand_fish += dam_fish
        grand_temp += dam_temp
        grand_flow += dam_flow

    conn.close()

    total = grand_fish + grand_temp + grand_flow
    
    print(" Database complete: salmon_data.db")
    print(f"   Fish passage : {grand_fish:,} records")
    print(f"   Temperature  : {grand_temp:,} records")
    print(f"   Flow         : {grand_flow:,} records")
    print(f"   Total        : {total:,} records")


if __name__ == "__main__":
    print(" Salmon Dashboard — Database Setup")
    
    create_tables()
    load_data()