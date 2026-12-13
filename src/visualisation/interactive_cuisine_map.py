import pandas as pd
import json
import os
import sys
import argparse

# Determine the project root based on this script's location
# Script is in src/visualisation/
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
DEFAULT_INPUT_DIR = os.path.join(PROJECT_ROOT, "data", "processed")
DEFAULT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
DEFAULT_DATA_DIR = os.path.join(PROJECT_ROOT, "data", "raw")

# City-specific currency mapping
CITY_CURRENCIES = {
    "adelaide": "$",
    # US cities
    "new_york": "$",
    "san_francisco": "$",
    "los_angeles": "$",
    "miami": "$",
    "chicago": "$",
    # UK cities
    "london": "£",
    # Euro cities
    "amsterdam": "€",
    "dublin": "€",
}
DEFAULT_CURRENCY = "£"

# ============================================================
# 1. LOAD AND PREPARE DATA
# ============================================================
def get_args():
    parser = argparse.ArgumentParser(description="Create interactive cuisine map")
    parser.add_argument("--input-dir", type=str, default=DEFAULT_INPUT_DIR, help="Input directory")
    parser.add_argument("--output-dir", type=str, default=DEFAULT_OUTPUT_DIR, help="Output directory")
    parser.add_argument("--city-name", type=str, default="adelaide", help="City name")
    parser.add_argument("--boroughs-file", type=str, default=None, help="Path to boroughs geojson (auto-detected from city name if not provided; suburbs are extracted from vicinity regardless)")
    return parser.parse_known_args()[0]

args = get_args()

INPUT_FILE = os.path.join(args.input_dir, f"{args.city_name}_hype_adjusted_ratings.csv")
# Auto-detect borough file based on city name if not explicitly provided
if args.boroughs_file is None:
    # Try city-specific borough file (e.g., newyork_boroughs.geojson for new_york)
    city_borough_file = os.path.join(DEFAULT_DATA_DIR, f"{args.city_name}_boroughs.geojson")
    if os.path.exists(city_borough_file):
        BOROUGH_FILE = city_borough_file
        print(f"Using borough file: {city_borough_file}")
    else:
        BOROUGH_FILE = None
        print(f"No borough file found for {args.city_name}, skipping borough overlay")
else:
    BOROUGH_FILE = args.boroughs_file

# Get currency symbol for the city
currency_symbol = CITY_CURRENCIES.get(args.city_name.lower(), DEFAULT_CURRENCY)
OUTPUT_FILE = os.path.join(args.output_dir, f"{args.city_name}_restaurants_interactive.html")
# Path for GitHub Pages docs site (served as docs/index.html)
DOCS_INDEX_FILE = os.path.join(PROJECT_ROOT, "docs", "index.html")

# Check if input file exists, if not try sample or fail
if not os.path.exists(INPUT_FILE):
    print(f"Warning: {INPUT_FILE} not found.")
print(f"Loading {INPUT_FILE}...")
try:
    df = pd.read_csv(INPUT_FILE)
except FileNotFoundError:
    print(f"Error: Could not find {INPUT_FILE}. Please run the analysis script first.")
    sys.exit(1)

# Ensure df is defined
if 'df' not in locals():
    print("Error: DataFrame not loaded.")
    sys.exit(1)

# Filter valid coordinates
df = df.dropna(subset=["lat", "lon"])

# --- EXTRACT SUBURBS FROM VICINITY FIELD ---
print("Extracting suburbs from vicinity...")
suburb_centers = {}

# --- ASSIGN BOROUGHS FROM GEOJSON (optional) ---
# Boroughs are assigned with a small stdlib GeoJSON point-in-polygon check
# instead of geopandas/shapely, so the map keeps working for cities with a
# boroughs file (e.g. new_york_boroughs.geojson) without those dependencies.
# Cities without such a file (e.g. adelaide) simply skip the borough filter
# and rely on the suburb extracted from vicinity above.
print("Assigning boroughs...")
borough_centers = {}
all_borough_names = []
df['borough'] = "Unknown"
try:
    if BOROUGH_FILE is None:
        raise FileNotFoundError("No borough file specified")
    with open(BOROUGH_FILE, encoding="utf-8") as fh:
        boroughs_geojson = json.load(fh)

    def _polygons(geometry):
        # Normalize Polygon/MultiPolygon coordinates to a list of polygons,
        # where each polygon is a list of rings (outer ring first, then holes).
        if not geometry:
            return []
        coords = geometry.get("coordinates") or []
        gtype = geometry.get("type")
        if gtype == "Polygon":
            return [coords]
        if gtype == "MultiPolygon":
            return list(coords)
        return []

    def _ring_contains(ring, x, y):
        # Ray-casting test for a single ring; coordinates are [lon, lat].
        inside = False
        if len(ring) < 3:
            return False
        j = len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i][0], ring[i][1]
            xj, yj = ring[j][0], ring[j][1]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
        return inside

    def _polygon_contains(polygon, x, y):
        if not polygon or not _ring_contains(polygon[0], x, y):
            return False
        # Exclude points inside holes.
        return not any(_ring_contains(hole, x, y) for hole in polygon[1:])

    borough_polygons = []  # (name, bbox, polygons); bbox = (min_lon, min_lat, max_lon, max_lat)
    for feature in boroughs_geojson.get("features") or []:
        props = feature.get("properties") or {}
        name = props.get("name") or props.get("borough_name")
        polygons = _polygons(feature.get("geometry"))
        if not name or not polygons:
            continue
        lons = [pt[0] for poly in polygons for ring in poly[:1] for pt in ring]
        lats = [pt[1] for poly in polygons for ring in poly[:1] for pt in ring]
        if not lons or not lats:
            continue
        bbox = (min(lons), min(lats), max(lons), max(lats))
        borough_polygons.append((str(name), bbox, polygons))
        # Bbox centre is a good enough fly-to target for a borough.
        borough_centers[str(name)] = [(bbox[1] + bbox[3]) / 2.0, (bbox[0] + bbox[2]) / 2.0]

    # Keep a complete list of borough names for the UI dropdown (even if
    # no restaurants are currently assigned to that borough).
    all_borough_names = sorted(borough_centers.keys())

    def _borough_for(lon, lat):
        for name, (min_lon, min_lat, max_lon, max_lat), polygons in borough_polygons:
            if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
                continue
            if any(_polygon_contains(poly, lon, lat) for poly in polygons):
                return name
        return "Unknown"

    df['borough'] = [_borough_for(float(lon), float(lat)) for lon, lat in zip(df["lon"], df["lat"])]
    print("Borough assignment complete.")
except Exception as e:
    print(f"Warning: Could not assign boroughs ({e}). Defaulting to 'Unknown'.")
    df['borough'] = "Unknown"
    borough_centers = {}
    all_borough_names = []

# Extract suburb from vicinity field (format: "address, suburb")
def extract_suburb(vicinity):
    if pd.isna(vicinity) or not vicinity:
        return "Unknown"
    vicinity_str = str(vicinity)
    if ',' in vicinity_str:
        # Extract the part after the last comma
        suburb = vicinity_str.split(',')[-1].strip()
        return suburb if suburb else "Unknown"
    return "Unknown"

df['suburb'] = df['vicinity'].apply(extract_suburb)

# Get unique suburbs
all_suburb_names = sorted([s for s in df['suburb'].unique() if s and s != "Unknown"])

print(f"Suburb extraction complete. Found {len(all_suburb_names)} unique suburbs.")

# Mean position per suburb, used to fly to a suburb when it is selected.
suburb_centers = {
    str(suburb): [float(group["lat"].mean()), float(group["lon"].mean())]
    for suburb, group in df[df['suburb'] != "Unknown"].groupby("suburb")
}

# Track if boroughs are available for UI
has_boroughs = len(all_borough_names) > 0

# Normalize cuisine column
def format_cuisine_name(c):
    c = str(c).replace("_", " ").title()
    if c == "Fish And Chips":
        return "Fish and Chips"
    if c == "Middle Eastern": # Already title cased, but ensuring consistency
        return "Middle Eastern"
    return c

df["cuisine"] = df["cuisine"].fillna("Unknown").apply(format_cuisine_name)

# Use all identified cuisines (no grouping into 'Other')
df["cuisine_group"] = df["cuisine"]

# Chain vs independent (expected in analysed CSV; fallback to 0=independent if missing)
if "is_chain" not in df.columns:
    df["is_chain"] = 0

# Bounds for initial map view (ensure categories outside central Adelaide still appear)
data_bounds = [
    [float(df["lat"].min()), float(df["lon"].min())],
    [float(df["lat"].max()), float(df["lon"].max())],
]

# Prepare data list for JSON
data_list = []
for _, row in df.iterrows():
    try:
        item = {
            "lat": round(float(row["lat"]), 5),
            "lon": round(float(row["lon"]), 5),
            "name": str(row["name"]).replace('"', ''),
            "cuisine": str(row["cuisine"]),
            "cuisine_group": str(row["cuisine_group"]),
            "rating": float(row["rating"]) if pd.notnull(row["rating"]) else 0.0,
            "reviews": int(row["user_ratings_total"]) if pd.notnull(row["user_ratings_total"]) else 0,
            "price": int(row["price_level"]) if pd.notnull(row["price_level"]) else 1,
            "vicinity": str(row["vicinity"]).replace('"', ''),
            "hype_residual": round(float(row["hype_residual"]), 2) if pd.notnull(row.get("hype_residual")) else 0.0,
            "suburb": str(row["suburb"]),
            "borough": str(row["borough"]),
            "is_chain": int(row["is_chain"]) if pd.notnull(row.get("is_chain")) else 0,
            "is_gem": int(row.get("is_gem")) if "is_gem" in df.columns and pd.notnull(row.get("is_gem")) else 0,
            "gem_score": float(row.get("gem_score")) if "gem_score" in df.columns and pd.notnull(row.get("gem_score")) else 0.0,
            "place_id": str(row["place_id"]) if pd.notnull(row.get("place_id")) else "",
            "website": str(row["website"]) if pd.notnull(row.get("website")) and str(row.get("website")) != "nan" else "",
        }
        data_list.append(item)
    except (ValueError, TypeError):
        continue

print(f"Exporting {len(data_list)} restaurants to HTML...")

# ============================================================
# 2. GENERATE HTML
# ============================================================

html_content = f"""
<!DOCTYPE html>
<html>
<head>
    <title>{args.city_name.replace("_", " ").title()} Restaurant Map</title>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    
    <!-- Google Fonts: Inter for a clean, professional look -->
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600&display=swap" rel="stylesheet">
    
    <!-- Leaflet CSS -->
    <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
     integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY="
     crossorigin=""/>
     
    <!-- Leaflet JS -->
    <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
     integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="
     crossorigin=""></script>

    <style>
        body {{ margin: 0; padding: 0; font-family: 'Inter', sans-serif; color: #333; }}
        #map {{ position: absolute; top: 0; bottom: 0; width: 100%; z-index: 1; }}
        
        /* --- Professional Sidebar --- */
        #sidebar {{
            position: absolute;
            top: 20px;
            left: 20px;
            bottom: 20px;
            width: 320px;
            background: rgba(255, 255, 255, 0.95);
            backdrop-filter: blur(10px);
            padding: 25px;
            border-radius: 12px;
            box-shadow: 0 8px 32px rgba(0,0,0,0.1);
            z-index: 1000;
            overflow-y: auto;
            display: flex;
            flex-direction: column;
            gap: 20px;
            transition: transform 0.3s ease;
        }}
        
        /* Mobile toggle */
        #sidebar-toggle {{
            display: none;
            position: absolute;
            top: 20px;
            left: 20px;
            z-index: 1001;
            background: white;
            border: none;
            padding: 10px;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            cursor: pointer;
        }}

        /* Fullscreen Button */
        #fullscreen-btn {{
            position: absolute;
            top: 20px;
            right: 60px;
            z-index: 1001;
            background: white;
            border: none;
            padding: 10px 15px;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            cursor: pointer;
            font-family: 'Inter', sans-serif;
            font-weight: 600;
            font-size: 13px;
            color: #333;
            transition: background 0.2s;
        }}
        #fullscreen-btn:hover {{ background: #f5f5f5; }}

        /* Help Button */
        #help-btn {{
            position: absolute;
            top: 20px;
            right: 170px;
            z-index: 1001;
            background: white;
            border: none;
            padding: 10px 15px;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            cursor: pointer;
            font-family: 'Inter', sans-serif;
            font-weight: 600;
            font-size: 13px;
            color: #333;
            transition: background 0.2s;
        }}
        #help-btn:hover {{ background: #f5f5f5; }}

        /* Modal Styling */
        .modal-overlay {{
            display: none;
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(0, 0, 0, 0.5);
            z-index: 2000;
            justify-content: center;
            align-items: center;
        }}
        .modal-content {{
            background: white;
            padding: 30px;
            border-radius: 12px;
            max-width: 500px;
            width: 90%;
            box-shadow: 0 20px 50px rgba(0,0,0,0.2);
            position: relative;
            animation: slideUp 0.3s ease;
        }}
        @keyframes slideUp {{
            from {{ transform: translateY(20px); opacity: 0; }}
            to {{ transform: translateY(0); opacity: 1; }}
        }}
        .close-modal {{
            position: absolute;
            top: 15px;
            right: 15px;
            background: none;
            border: none;
            font-size: 24px;
            cursor: pointer;
            color: #666;
        }}
        .tutorial-step {{
            margin-bottom: 20px;
            display: flex;
            gap: 15px;
        }}
        .step-icon {{
            width: 40px;
            height: 40px;
            background: #f0f0f0;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 600;
            flex-shrink: 0;
        }}

        h1 {{ margin: 0; font-size: 22px; font-weight: 600; color: #1a1a1a; letter-spacing: -0.5px; }}
        h2 {{ margin: 0 0 10px 0; font-size: 13px; text-transform: uppercase; letter-spacing: 1px; color: #888; font-weight: 600; }}
        
        .control-section {{ border-bottom: 1px solid #eee; padding-bottom: 20px; }}
        .control-section:last-child {{ border-bottom: none; }}

        /* Inputs */
        input[type="text"] {{
            width: 100%;
            padding: 12px;
            border: 1px solid #e0e0e0;
            border-radius: 8px;
            font-family: 'Inter', sans-serif;
            font-size: 14px;
            box-sizing: border-box;
            transition: border-color 0.2s;
        }}
        input[type="text"]:focus {{ outline: none; border-color: #333; }}

        select {{
            width: 100%;
            padding: 10px;
            border: 1px solid #e0e0e0;
            border-radius: 8px;
            font-family: 'Inter', sans-serif;
            font-size: 14px;
            background-color: white;
            cursor: pointer;
        }}

        /* Toggle Switch */
        .toggle-container {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 15px;
            cursor: pointer;
        }}
        .toggle-label {{ font-size: 14px; font-weight: 500; color: #333; }}
        .toggle-switch {{
            position: relative;
            width: 40px;
            height: 20px;
            background: #e0e0e0;
            border-radius: 20px;
            transition: background 0.3s;
        }}
        .toggle-switch::after {{
            content: '';
            position: absolute;
            top: 2px;
            left: 2px;
            width: 16px;
            height: 16px;
            background: white;
            border-radius: 50%;
            transition: transform 0.3s;
            box-shadow: 0 1px 3px rgba(0,0,0,0.2);
        }}
        input[type="checkbox"] {{ display: none; }}
        input[type="checkbox"]:checked + .toggle-switch {{ background: #2a9d8f; }}
        input[type="checkbox"]:checked + .toggle-switch::after {{ transform: translateX(20px); }}

        /* Custom Range Slider */
        .range-container {{ margin-top: 10px; }}
        .range-header {{ display: flex; justify-content: space-between; font-size: 13px; margin-bottom: 8px; font-weight: 500; }}
        input[type=range] {{
            width: 100%;
            -webkit-appearance: none;
            background: transparent;
        }}
        input[type=range]::-webkit-slider-thumb {{
            -webkit-appearance: none;
            height: 16px;
            width: 16px;
            border-radius: 50%;
            background: #1a1a1a;
            cursor: pointer;
            margin-top: -6px;
        }}
        input[type=range]::-webkit-slider-runnable-track {{
            width: 100%;
            height: 4px;
            cursor: pointer;
            background: #e0e0e0;
            border-radius: 2px;
        }}

        /* Price Filter Buttons */
        .price-buttons {{ display: flex; gap: 8px; }}
        .price-btn {{
            flex: 1;
            padding: 8px;
            border: 1px solid #e0e0e0;
            background: white;
            border-radius: 6px;
            cursor: pointer;
            font-size: 13px;
            font-weight: 500;
            transition: all 0.2s;
            text-align: center;
        }}
        .price-btn.active {{
            background: #1a1a1a;
            color: white;
            border-color: #1a1a1a;
        }}

        /* Stats & Legend */
        .stats {{ 
            background: #f8f9fa; 
            padding: 15px; 
            border-radius: 8px; 
            font-size: 13px; 
            color: #555;
            text-align: center;
        }}
        .stats strong {{ color: #1a1a1a; font-size: 16px; display: block; margin-bottom: 4px; }}

        .legend-header {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; margin: 0 0 10px 0; }}
        .legend-header h2 {{ margin: 0; }}
        .legend-actions {{ display: flex; gap: 8px; margin: 0; }}
        .legend-actions button {{
            padding: 4px 8px;
            border: 1px solid #e0e0e0;
            background: white;
            border-radius: 6px;
            cursor: pointer;
            font-size: 11px;
            font-weight: 600;
            line-height: 1;
            white-space: nowrap;
            transition: all 0.2s;
        }}
        .legend-actions button:hover {{ background: #f0f0f0; }}

        .legend {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; max-height: 150px; overflow-y: auto; }}
        .legend-item {{ display: flex; align-items: center; font-size: 12px; color: #555; cursor: pointer; padding: 2px; border-radius: 4px; user-select: none; }}
        .legend-item:hover {{ background: #f0f0f0; }}
        .legend-item.inactive {{ opacity: 0.35; }}
        .color-dot {{ width: 8px; height: 8px; border-radius: 50%; margin-right: 8px; flex-shrink: 0; }}

        /* Popup Styling */
        .leaflet-popup-content-wrapper {{ border-radius: 8px; box-shadow: 0 4px 20px rgba(0,0,0,0.15); padding: 0; }}
        .leaflet-popup-content {{ margin: 0; width: 260px !important; }}
        .popup-header {{ background: #1a1a1a; color: white; padding: 12px 15px; border-radius: 8px 8px 0 0; }}
        .popup-title {{ font-weight: 600; font-size: 15px; margin: 0; }}
        .popup-body {{ padding: 15px; font-size: 13px; line-height: 1.5; }}
        .popup-meta {{ display: flex; justify-content: space-between; margin-bottom: 8px; color: #666; }}
        .popup-rating {{ font-weight: 600; color: #1a1a1a; display: flex; align-items: center; gap: 4px; }}
        .star-icon {{ color: #f59e0b; }}
        .popup-links {{
            display: flex;
            gap: 8px;
            margin-top: 12px;
        }}
        .popup-link {{
            flex: 1;
            text-align: center;
            background: #f0f0f0;
            color: #333;
            text-decoration: none;
            padding: 8px;
            border-radius: 6px; 
            font-weight: 500;
            transition: background 0.2s;
        }}
        .popup-link:hover {{ background: #e0e0e0; }}
        
        .underrated-badge {{
            background: #2a9d8f;
            color: white;
            padding: 2px 6px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 600;
            margin-left: 5px;
        }}

        /* Gem marker (diamond) */
        .gem-marker {{
            background: transparent;
            border: none;
        }}
        .gem-marker-inner {{
            width: 18px;
            height: 18px;
            border-radius: 4px;
            transform: rotate(45deg);
            box-shadow: 0 2px 6px rgba(0,0,0,0.35);
            border: 2px solid #111;
        }}

        @media (max-width: 768px) {{
            #sidebar {{ transform: translateX(-110%); width: 85%; left: 0; top: 0; bottom: 0; border-radius: 0; }}
            #sidebar.open {{ transform: translateX(0); }}
            #sidebar-toggle {{ display: block; }}
            #fullscreen-btn {{ display: none; }} /* Hide fullscreen on mobile as it's less useful/buggy */
        }}
    </style>
</head>
<body>

<button id="sidebar-toggle" onclick="toggleSidebar()">☰ Filters</button>
<button id="fullscreen-btn" onclick="toggleFullscreen()">⛶ Fullscreen</button>
<button id="help-btn" onclick="toggleHelp()">? Help</button>

<div id="helpModal" class="modal-overlay" onclick="if(event.target === this) toggleHelp()">
    <div class="modal-content">
        <button class="close-modal" onclick="toggleHelp()">×</button>
        <h2 style="font-size: 20px; color: #1a1a1a; margin-bottom: 20px;">How to use this map</h2>
        
        <div class="tutorial-step">
            <div class="step-icon">💎</div>
            <div>
                <strong>Find Underrated Gems</strong>
                <p style="margin: 5px 0 0 0; color: #666; font-size: 13px;">Toggle "Highlight Underrated Gems" to see spots where our machine learning model thinks the rating should be higher than it is.</p>
            </div>
        </div>

        <div class="tutorial-step">
            <div class="step-icon">🔍</div>
            <div>
                <strong>Filter & Search</strong>
                <p style="margin: 5px 0 0 0; color: #666; font-size: 13px;">Use the sidebar to filter by suburb or borough, cuisine, price, rating, or search for a specific restaurant name.</p>
            </div>
        </div>

        <div class="tutorial-step">
            <div class="step-icon">🎨</div>
            <div>
                <strong>Explore Cuisines</strong>
                <p style="margin: 5px 0 0 0; color: #666; font-size: 13px;">Click cuisines in the "Cuisines Legend" to show/hide them on the map, or use the Select all / Deselect all button.</p>
            </div>
        </div>
        
        <button onclick="toggleHelp()" style="width: 100%; padding: 12px; background: #1a1a1a; color: white; border: none; border-radius: 8px; font-weight: 600; cursor: pointer; margin-top: 10px;">Got it!</button>
    </div>
</div>

<div id="sidebar">
    <div class="control-section">
        <h1>{args.city_name.replace("_", " ").title()} Food Map</h1>
        <div style="font-size: 11px; color: #999; margin-top: 4px;">
            Created by <a href="https://www.ysouilmi.com/" target="_blank" style="color: #666; text-decoration: none; font-weight: 500;">Yassine Souilmi</a> using modified code from <a href="https://laurenleek.eu" target="_blank" style="color: #666; text-decoration: none; font-weight: 500;">Lauren Leek</a>
        </div>
    </div>

    <div class="control-section">
        <input type="text" id="searchInput" placeholder="Search by name..." oninput="updateMap()">
    </div>

    <div class="control-section">
        <h2>Filters</h2>
        
        <label class="toggle-container">
            <span class="toggle-label">Highlight Underrated Gems</span>
            <input type="checkbox" id="underratedToggle" onchange="updateMap()">
            <div class="toggle-switch"></div>
        </label>

        <label class="toggle-container">
            <span class="toggle-label">Only Independents</span>
            <input type="checkbox" id="independentToggle" onchange="updateMap()">
            <div class="toggle-switch"></div>
        </label>
        
        <div style="margin-bottom: 15px;">
            <label style="display:block; font-size:12px; font-weight:500; margin-bottom:5px;">Suburb</label>
            <select id="suburbSelect" onchange="onSuburbChange()">
                <option value="All">All Suburbs</option>
            </select>
        </div>

        {'''<div style="margin-bottom: 15px;">
            <label style="display:block; font-size:12px; font-weight:500; margin-bottom:5px;">Borough</label>
            <select id="boroughSelect" onchange="onBoroughChange()">
                <option value="All">All Boroughs</option>
            </select>
        </div>''' if has_boroughs else ''}

        <div style="margin-bottom: 15px;">
            <label style="display:block; font-size:12px; font-weight:500; margin-bottom:5px;">Cuisine</label>
            <select id="cuisineSelect" onchange="onCuisineChange()">
                <option value="All">All Cuisines</option>
            </select>
        </div>

        <div class="range-container">
            <div class="range-header">
                <span>Min Rating</span>
                <span id="ratingVal">0.0</span>
            </div>
            <input type="range" id="ratingRange" min="0" max="5" step="0.1" value="0" oninput="updateMap()">
        </div>

        <div class="range-container">
            <div class="range-header">
                <span>Min Reviews</span>
                <span id="reviewVal">0</span>
            </div>
            <input type="range" id="reviewRange" min="0" max="500" step="10" value="0" oninput="updateMap()">
        </div>
    </div>

    <div class="control-section">
        <h2>Price Level</h2>
        <div class="price-buttons" id="priceFilters">
            <div class="price-btn active" onclick="togglePrice(1, this)">{currency_symbol}</div>
            <div class="price-btn active" onclick="togglePrice(2, this)">{currency_symbol * 2}</div>
            <div class="price-btn active" onclick="togglePrice(3, this)">{currency_symbol * 3}</div>
            <div class="price-btn active" onclick="togglePrice(4, this)">{currency_symbol * 4}</div>
        </div>
    </div>

    <div class="control-section">
        <div class="legend-header">
            <h2>Cuisines Legend</h2>
            <div class="legend-actions">
                <button id="toggleAllCuisinesBtn" onclick="toggleAllCuisines()">Deselect all</button>
            </div>
        </div>
        <div id="legend" class="legend"></div>
    </div>

    <div class="stats" id="stats">
        <strong>0</strong> restaurants visible
    </div>

    <div style="font-size: 10px; color: #999; margin-top: 20px; padding-top: 15px; border-top: 1px solid #eee; text-align: center;">
        <div style="margin-bottom: 5px;">
            License: <a href="https://creativecommons.org/licenses/by-nc-sa/4.0/" target="_blank" style="color: #666; text-decoration: underline;">CC BY-NC-SA 4.0</a>
        </div>
        <div style="font-size: 9px; color: #bbb;">
            Original code: <a href="https://laurenleek.eu" target="_blank" style="color: #999; text-decoration: underline;">MIT License</a>
        </div>
    </div>
</div>

<div id="map"></div>

<script>
    // --- Data ---
    var restaurants = {json.dumps(data_list)};
    var suburbCenters = {json.dumps(suburb_centers)};
    var allSuburbs = {json.dumps(all_suburb_names)};
    var boroughCenters = {json.dumps(borough_centers)};
    var allBoroughs = {json.dumps(all_borough_names)};
    var dataBounds = {json.dumps(data_bounds)};
    
    // --- State ---
    var activePrices = [1, 2, 3, 4];
    var hasGemFlag = restaurants.some(function(r) {{ return r.is_gem === 1; }});
    var activeCuisines = new Set();
    
    // --- Map Init ---
    var map = L.map('map', {{preferCanvas: true, zoomControl: false}}).setView([-34.9105, 138.5633], 12);
    
    // Move zoom control to top right
    L.control.zoom({{ position: 'topright' }}).addTo(map);

    L.tileLayer('https://{{s}}.basemaps.cartocdn.com/light_all/{{z}}/{{x}}/{{y}}{{r}}.png', {{
        attribution: '&copy; OpenStreetMap &copy; CARTO',
        subdomains: 'abcd',
        maxZoom: 20
    }}).addTo(map);

    // Ensure the initial view includes all points (important when data contains areas outside central Adelaide)
    try {{
        map.fitBounds(dataBounds, {{ padding: [30, 30] }});
    }} catch (e) {{
        // Fallback to default Adelaide view if bounds are invalid
    }}

    var markersLayer = L.layerGroup().addTo(map);

    // --- Colors ---
    // A more professional, muted palette
    var colors = [
        "#e63946", "#2a9d8f", "#e9c46a", "#f4a261", "#264653", 
        "#8d99ae", "#ef476f", "#06d6a0", "#118ab2", "#073b4c",
        "#9b5de5", "#f15bb5", "#fee440", "#00bbf9", "#00f5d4",
        "#606c38", "#283618", "#dda15e", "#bc6c25", "#333333"
    ];
    
    // Fixed colors for key cuisines to ensure consistency
    var fixedColors = {{
        "Pub": "#d62828",          // Red
        "British": "#003049",      // Dark Blue
        "Italian": "#2a9d8f",      // Teal
        "Indian": "#e9c46a",       // Yellow
        "Chinese": "#f4a261",      // Orange
        "Japanese": "#9b5de5",     // Purple
        "French": "#00bbf9",       // Light Blue
        "American": "#333333",     // Dark Grey
        "Cafe": "#bc6c25",         // Brown
        "Coffee": "#bc6c25",       // Brown
        "Pizza": "#e76f51",        // Burnt Orange
        "Burger": "#8d99ae",       // Grey Blue
        "Thai": "#06d6a0",         // Green
        "Turkish": "#ef476f",      // Pink
        "Middle Eastern": "#dda15e", // Tan
        "Unknown": "#999999"       // Neutral grey for unknown cuisine
    }};
    
    var cuisineColors = {{}};
    var uniqueCuisines = [...new Set(restaurants.map(r => r.cuisine_group))].sort();
    // Populate suburb dropdown from the restaurant data (all suburbs),
    // extracted from the vicinity field.
    var uniqueSuburbs = (allSuburbs && allSuburbs.length)
        ? [...allSuburbs]
        : [...new Set(restaurants.map(r => r.suburb))].sort();
    // Populate borough dropdown from the GeoJSON list (all boroughs),
    // but fall back to restaurant-derived boroughs if GeoJSON load failed.
    var uniqueBoroughs = (allBoroughs && allBoroughs.length)
        ? [...allBoroughs]
        : [...new Set(restaurants.map(r => r.borough))].sort();

    // Pin key cuisines to the top so they're always visible in the dropdown/legend
    var cuisinePriority = {{ "Pub": 0, "British": 1 }};
    uniqueCuisines.sort((a, b) => {{
        var pa = (a in cuisinePriority) ? cuisinePriority[a] : 999;
        var pb = (b in cuisinePriority) ? cuisinePriority[b] : 999;
        if (pa !== pb) return pa - pb;
        return a.localeCompare(b);
    }});
    
    if (uniqueCuisines.includes("Other")) {{
        uniqueCuisines = uniqueCuisines.filter(c => c !== "Other");
        uniqueCuisines.push("Other");
    }}
    
    uniqueCuisines.forEach((c, i) => {{
        if (fixedColors[c]) {{
            cuisineColors[c] = fixedColors[c];
        }} else {{
            cuisineColors[c] = colors[i % colors.length];
        }}
    }});

    // --- Populate UI ---
    var select = document.getElementById('cuisineSelect');
    uniqueCuisines.forEach(c => {{
        var opt = document.createElement('option');
        opt.value = c;
        opt.innerHTML = c;
        select.appendChild(opt);
    }});

    var suburbSelect = document.getElementById('suburbSelect');
    uniqueSuburbs.forEach(s => {{
        if (s === "Unknown") return;
        var opt = document.createElement('option');
        opt.value = s;
        opt.innerHTML = s;
        suburbSelect.appendChild(opt);
    }});

    activeCuisines = new Set(uniqueCuisines);

    var boroughSelect = document.getElementById('boroughSelect');
    if (boroughSelect) {{
        uniqueBoroughs.forEach(b => {{
            if (b === "Unknown") return;
            var opt = document.createElement('option');
            opt.value = b;
            opt.innerHTML = b;
            boroughSelect.appendChild(opt);
        }});
    }}

    var legend = document.getElementById('legend');
    uniqueCuisines.forEach(c => {{
        var item = document.createElement('div');
        item.className = 'legend-item';
        item.dataset.cuisine = c;
        item.innerHTML = `<div class="color-dot" style="background:${{cuisineColors[c]}}"></div>${{c}}`;
        item.onclick = () => {{
            select.value = "All";
            if (activeCuisines.has(c)) {{
                activeCuisines.delete(c);
            }} else {{
                activeCuisines.add(c);
            }}
            updateLegendUI();
            updateToggleAllCuisinesButton();
            updateMap();
        }};
        legend.appendChild(item);
    }});

    function updateLegendUI() {{
        var items = document.querySelectorAll('#legend .legend-item');
        items.forEach(el => {{
            var c = el.dataset.cuisine;
            el.classList.toggle('inactive', !activeCuisines.has(c));
        }});
    }}

    function updateToggleAllCuisinesButton() {{
        var btn = document.getElementById('toggleAllCuisinesBtn');
        if (!btn) return;
        btn.innerText = (activeCuisines.size === uniqueCuisines.length) ? 'Deselect all' : 'Select all';
    }}

    function toggleAllCuisines() {{
        if (activeCuisines.size === uniqueCuisines.length) {{
            activeCuisines = new Set();
        }} else {{
            activeCuisines = new Set(uniqueCuisines);
        }}
        select.value = "All";
        updateLegendUI();
        updateToggleAllCuisinesButton();
        updateMap();
    }}

    function onCuisineChange() {{
        var selectedCuisine = document.getElementById('cuisineSelect').value;
        if (selectedCuisine === "All") {{
            activeCuisines = new Set(uniqueCuisines);
        }} else {{
            activeCuisines = new Set([selectedCuisine]);
        }}
        updateLegendUI();
        updateToggleAllCuisinesButton();
        updateMap();
    }}

    // --- Logic ---
    function togglePrice(level, btn) {{
        if (activePrices.includes(level)) {{
            activePrices = activePrices.filter(p => p !== level);
            btn.classList.remove('active');
        }} else {{
            activePrices.push(level);
            btn.classList.add('active');
        }}
        updateMap();
    }}

    function toggleSidebar() {{
        document.getElementById('sidebar').classList.toggle('open');
    }}

    function toggleFullscreen() {{
        if (!document.fullscreenElement) {{
            document.documentElement.requestFullscreen().catch(err => {{
                console.log(`Error attempting to enable fullscreen: ${{err.message}}`);
            }});
        }} else {{
            if (document.exitFullscreen) {{
                document.exitFullscreen();
            }}
        }}
    }}

    function toggleHelp() {{
        const modal = document.getElementById('helpModal');
        modal.style.display = modal.style.display === 'flex' ? 'none' : 'flex';
    }}

    function onSuburbChange() {{
        var s = document.getElementById('suburbSelect').value;
        if (s !== "All" && suburbCenters[s]) {{
            // Fly to suburb centroid
            // Zoom level 13 is usually good for a suburb view
            map.flyTo(suburbCenters[s], 13, {{
                animate: true,
                duration: 1.5
            }});
        }} else if (s === "All") {{
            // Reset to the initial view covering all points
            try {{ map.fitBounds(dataBounds, {{ padding: [30, 30] }}); }} catch (e) {{}}
        }}
        updateMap();
    }}

    function onBoroughChange() {{
        var boroughEl = document.getElementById('boroughSelect');
        if (!boroughEl) return;
        var b = boroughEl.value;
        if (b !== "All" && boroughCenters[b]) {{
            // Fly to borough centroid
            // Zoom level 13 is usually good for a borough view
            map.flyTo(boroughCenters[b], 13, {{
                animate: true,
                duration: 1.5
            }});
        }} else if (b === "All") {{
            // Reset to the initial view covering all points
            try {{ map.fitBounds(dataBounds, {{ padding: [30, 30] }}); }} catch (e) {{}}
        }}
        updateMap();
    }}

    // Helper to get color for hype score
    function getHypeColor(score) {{
        // Gradient from Yellow (0.0) to Green (1.0+)
        // Simple thresholding for now
        if (score >= 1.0) return "#006400"; // Dark Green
        if (score >= 0.5) return "#2a9d8f"; // Teal
        if (score >= 0.2) return "#e9c46a"; // Yellow-Orange
        return "#f4a261"; // Orange
    }}

    function updateMap() {{
        var selectedCuisine = document.getElementById('cuisineSelect').value;
        var selectedSuburb = document.getElementById('suburbSelect').value;
        var boroughEl = document.getElementById('boroughSelect');
        var selectedBorough = boroughEl ? boroughEl.value : "All";
        var minRating = parseFloat(document.getElementById('ratingRange').value);
        var minReviews = parseInt(document.getElementById('reviewRange').value);
        var searchText = document.getElementById('searchInput').value.toLowerCase();
        var showUnderrated = document.getElementById('underratedToggle').checked;
        var onlyIndependents = document.getElementById('independentToggle').checked;
        
        document.getElementById('ratingVal').innerText = minRating.toFixed(1);
        document.getElementById('reviewVal').innerText = minReviews;
        
        markersLayer.clearLayers();
        
        var count = 0;
        
        restaurants.forEach(r => {{
            // Filters
            if (onlyIndependents) {{
                // is_chain: 1 => chain, 0 => independent
                if (r.is_chain === 1) return;
            }}

            if (showUnderrated) {{
                if (hasGemFlag) {{
                    if (r.is_gem !== 1) return;
                }} else {{
                    if (r.hype_residual <= 0.05) return;
                }}
            }}

            if (selectedCuisine !== "All") {{
                if (r.cuisine_group !== selectedCuisine) return;
            }} else {{
                if (!activeCuisines.has(r.cuisine_group)) return;
            }}
            if (selectedSuburb !== "All" && r.suburb !== selectedSuburb) return;
            if (selectedBorough !== "All" && r.borough !== selectedBorough) return;
            if (r.rating < minRating) return;
            if (r.reviews < minReviews) return;
            if (!activePrices.includes(r.price)) return;
            if (searchText && !r.name.toLowerCase().includes(searchText)) return;
            
            count++;
            
            var isGem = (r.is_gem === 1);
            var color = cuisineColors[r.cuisine_group] || "#333";
            var radius = 6;

            var marker;
            if (isGem) {{
                // Use a diamond-shaped marker for gems
                var iconHtml = '<div class=\"gem-marker-inner\" style=\"background:' + color + ';\"></div>';
                marker = L.marker([r.lat, r.lon], {{
                    icon: L.divIcon({{
                        className: 'gem-marker',
                        html: iconHtml,
                        iconSize: [20, 20],
                        iconAnchor: [10, 10]
                    }})
                }});
            }} else {{
                marker = L.circleMarker([r.lat, r.lon], {{
                    radius: radius,
                    fillColor: color,
                    color: "white",
                    weight: 1,
                    opacity: 1,
                    fillOpacity: 0.9
                }});
            }}
            
            var priceStr = r.price > 0 ? '{currency_symbol}'.repeat(r.price) : '?';
            var hypeBadge = "";
            if (isGem || r.hype_residual > 0.1) {{
                hypeBadge = `<span class="underrated-badge" title="Model thinks this place is underrated by about ${{r.hype_residual}} stars">💎 +${{r.hype_residual}}</span>`;
            }}
            
            var mapsUrl = r.place_id
                ? `https://www.google.com/maps/place/?q=place_id:${{r.place_id}}`
                : `https://www.google.com/maps/search/?api=1&query=${{r.lat}},${{r.lon}}`;
            var websiteLink = r.website
                ? `<a href="${{r.website}}" target="_blank" class="popup-link">Website</a>`
                : '';

            var popupContent = `
                <div class="popup-header" style="${{showUnderrated ? 'background:'+color : ''}}">
                    <h3 class="popup-title">${{r.name}}</h3>
                </div>
                <div class="popup-body">
                    <div class="popup-meta">
                        <span>${{r.cuisine}}</span>
                        <span>${{priceStr}}</span>
                    </div>
                    <div class="popup-rating">
                        <span class="star-icon">★</span> ${{r.rating}}
                        <span style="color:#888; font-weight:400; font-size:12px; margin-left:4px;">(${{r.reviews}} reviews)</span>
                        ${{hypeBadge}}
                    </div>
                    <p style="margin: 8px 0 0 0; color: #555;">${{r.vicinity}}</p>
                    <div class="popup-links">
                        <a href="${{mapsUrl}}" target="_blank" class="popup-link">View on Google Maps</a>
                        ${{websiteLink}}
                    </div>
                </div>
            `;
            
            marker.bindPopup(popupContent);
            markersLayer.addLayer(marker);
        }});
        
        document.getElementById('stats').innerHTML = `<strong>${{count.toLocaleString()}}</strong> restaurants visible`;
    }}
    
    // Initial Load
    updateLegendUI();
    updateToggleAllCuisinesButton();
    updateMap();
    
    // Show help modal on startup
    setTimeout(toggleHelp, 500); // Small delay for smooth entrance

</script>

</body>
</html>
"""

# Ensure output and docs directories exist
os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)
os.makedirs(os.path.dirname(DOCS_INDEX_FILE), exist_ok=True)

# Write main HTML output
with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
    f.write(html_content)

# Also write to docs/index.html for GitHub Pages hosting
with open(DOCS_INDEX_FILE, "w", encoding="utf-8") as f:
    f.write(html_content)

print(f"Done! Map saved to {OUTPUT_FILE} and {DOCS_INDEX_FILE}")
