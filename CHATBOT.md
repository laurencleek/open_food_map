# 🍽️ Open Food Map — Chatbot & Report Generator

Open Food Map is an AI-powered assistant that answers natural-language questions about restaurants across five cities — **London, Amsterdam, Dublin, New York, and Miami** — by combining real restaurant data with a machine-learning "hype residual" score that surfaces hidden gems the crowds haven't found yet. Alongside the chatbot, the project ships a report generator that turns the same underlying data into polished **Markdown** and **PDF** city reports. The whole thing is built with **Google Gemini** (function calling), **pandas**, **ReportLab**, and an optional **Flask** web UI.

---

## 📑 Table of Contents

1. [What it does](#-what-it-does)
2. [Project structure](#-project-structure)
3. [Setup](#-setup)
4. [Running the chatbot (CLI)](#-running-the-chatbot-cli)
5. [Running the chatbot (Web)](#-running-the-chatbot-web)
6. [Generating reports (PDF / MD)](#-generating-reports-pdf--md)
7. [Example queries](#-example-queries)
8. [How it works](#-how-it-works)
9. [Updating the data](#-updating-the-data)
10. [Adding a new city](#-adding-a-new-city)
11. [Troubleshooting](#-troubleshooting)
12. [Files cheat-sheet](#-files-cheat-sheet)
13. [Quick reference](#-quick-reference)

---

## 🎯 What it does

| Feature | Description |
|---|---|
| **Chatbot (CLI)** | Ask natural-language questions about restaurants in your terminal. The agent decides which Python tools to call and answers using real data. |
| **Chatbot (Web)** | The same brain behind a browser UI, with suggestion chips, a typing indicator, and multi-turn memory for the session. |
| **Report generator** | Produces a full data-driven report for any supported city, in Markdown, PDF, or both. |
| **Underrated analysis** | Every restaurant has a `hype_residual` score = actual rating − expected rating. A positive score means the place is a hidden gem relative to how many reviews it has. |

---

## 📁 Project structure

```
open_food_map/
├── data/
│   ├── raw/                          # collected CSVs from Google Maps
│   ├── processed/                    # analyzed CSVs (used by the chatbot)
│   │   └── {city}_hype_adjusted_ratings.csv
│   └── sample/
├── reports/                          # generated reports land here
├── src/
│   ├── agent/
│   │   ├── chatbot.py                # CLI chatbot + Gemini function calling
│   │   ├── report_generator.py       # MD + PDF report builder
│   │   └── tools.py                  # Python functions the agent can call
│   ├── analysis/
│   │   └── analyze_underrated.py     # computes hype_residual per restaurant
│   ├── data_collection/
│   │   └── collect_data.py           # scrapes Google Maps
│   └── visualization/
│       └── interactive_cuisine_map.py
├── tests/
├── web_app.py                        # Flask web UI
├── requirements.txt
├── .env                              # GEMINI_API_KEY, GEMINI_MODEL
└── CHATBOT.md                        # ← you are here
```

---

## ⚙️ Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

`requirements.txt` includes:

```
pandas
numpy
scikit-learn
geopandas
shapely
requests
python-dotenv
pytest

google-genai>=1.0.0
reportlab>=4.0.0
flask>=2.0.0
```

### 2. Configure `.env`

Create a `.env` file in the project root:

```env
GEMINI_API_KEY=your_google_gemini_api_key_here
GEMINI_MODEL=gemini-3.6-flash

# Only needed if you want to re-scrape Google Maps data
GOOGLE_MAPS_API_KEY=your_google_maps_api_key_here
```

You can get a Gemini API key for free at **https://aistudio.google.com/apikey**.

### 3. Make sure processed data exists

The chatbot reads its data from CSVs in `data/processed/`. If those files aren't there yet, generate them:

```bash
python -m src.analysis.analyze_underrated --city-name amsterdam
python -m src.analysis.analyze_underrated --city-name london
python -m src.analysis.analyze_underrated --city-name dublin
python -m src.analysis.analyze_underrated --city-name new_york
python -m src.analysis.analyze_underrated --city-name miami
```

Each run reads the matching raw CSV, fits the hype model, and writes out `data/processed/{city}_hype_adjusted_ratings.csv`.

---

## 💬 Running the chatbot (CLI)

Start the terminal chatbot with:

```bash
python -m src.agent.chatbot
```

You'll see something like this:

```
+----------------------------------------------------------------+
|  Open Food Map Assistant                                       |
|  Ask about restaurants in London, Amsterdam, Dublin,          |
|  New York, or Miami. Type 'quit' to exit.                     |
+----------------------------------------------------------------+

You: What are the best restaurants in Amsterdam?
   [tool] get_top_restaurants({'city': 'amsterdam'})

Assistant
------------------------------------------------------------------
Here are the top-rated restaurants in Amsterdam:

  1. Sushi Noord — 5.0 stars (267 reviews)
     Japanese · Budget · Amsterdam Noord
     Fresh, high-quality sushi and a local favourite.

  2. donnybap — 5.0 stars (66 reviews)
     Korean · Budget · Tt. Melaniaweg 7
     Excellent Korean rice bowls.

  3. De Sering — 4.9 stars (142 reviews)
     French · Mid-range · Jordaan
     Cosy neighbourhood bistro with a seasonal menu.

Would you like to explore hidden gems or filter by cuisine?
------------------------------------------------------------------

You: What about hidden gems there?
   [tool] get_underrated_restaurants({'city': 'amsterdam'})

Assistant
------------------------------------------------------------------
These Amsterdam spots are punching well above their review counts:

  1. Toko Joyce — hype_residual +0.61
     Indonesian · Budget · De Pijp
     Only 34 reviews, but the rating suggests it should have far more.

  2. Bakkerij Paul Année — hype_residual +0.48
     Bakery · Budget · Amsterdam Centrum

Want me to check another city or a specific cuisine?
------------------------------------------------------------------

You: quit
Goodbye!
```

Type `quit`, `exit`, or `q` at any time to stop the session.

---

## 🌐 Running the chatbot (Web)

Start the Flask web UI with:

```bash
python web_app.py
```

Then open **http://127.0.0.1:5000** in your browser.

The web UI includes:

- A dark modern theme with a warm accent palette
- Suggestion chips so you can get started without typing
- A typing indicator while the agent is thinking
- Multi-turn memory within the session
- An auto-growing input box (Enter sends, Shift+Enter adds a newline)

> **Note:** The built-in Flask dev server is fine for local use only. For any real deployment, put it behind a production WSGI server such as `waitress` or `gunicorn`.

To stop the server, press `Ctrl+C` in the terminal where it's running.

---

## 📄 Generating reports (PDF / MD)

The report generator produces a complete, data-driven analysis of a single city.

### Commands

| Command | Output |
|---|---|
| `python -m src.agent.report_generator amsterdam` | PDF only (default) |
| `python -m src.agent.report_generator amsterdam md` | Markdown only |
| `python -m src.agent.report_generator amsterdam pdf` | PDF only |
| `python -m src.agent.report_generator amsterdam both` | Both PDF and Markdown |

### Where files land

Reports are timestamped and saved to the `reports/` directory:

```
reports/
├── amsterdam_restaurant_report_20260913_103348.md
└── amsterdam_restaurant_report_20260913_103348.pdf
```

### What each report contains

1. **Executive Summary**
2. **Key Statistics** — total restaurants, average rating, average reviews, independence share
3. **Top Cuisines** — dominant cuisines with insights
4. **Top-Rated Restaurants** — top 10 with notes
5. **Hidden Gems (Underrated)** — top 10 ranked by `hype_residual`
6. **Borough Analysis** — best-performing neighbourhoods
7. **Recommendations** — 3–5 actionable tips
8. **Methodology** — a plain-English explanation of the hype model

### Preview a Markdown report

```bash
# Windows
type reports\amsterdam_restaurant_report_*.md

# macOS / Linux
cat reports/amsterdam_restaurant_report_*.md
```

### Open a PDF report

```bash
# Windows
start reports\amsterdam_restaurant_report_*.pdf

# macOS
open reports/amsterdam_restaurant_report_*.pdf

# Linux
xdg-open reports/amsterdam_restaurant_report_*.pdf
```

---

## 💡 Example queries

### Best restaurants

```
What are the best restaurants in Amsterdam?
Top 5 Italian places in New York.
Show me the highest-rated restaurants in Dublin.
```

### Hidden gems

```
What are the most underrated restaurants in London?
Show me hidden gems in Amsterdam.
Which places punch above their weight in Miami?
```

### Cuisine-specific

```
Best Korean food in Amsterdam.
Top sushi restaurants in London.
Where can I get good tacos in New York?
```

### Neighbourhood questions

```
Which borough in London has the best food scene?
What's the food like in Amsterdam Noord?
Average rating by neighbourhood in Dublin.
```

### Stats & overviews

```
Give me stats for Amsterdam.
How many restaurants are in Dublin?
What are the top cuisines in London?
```

### Finding a specific place

```
Find "Sushi Noord" in Amsterdam.
Search for "De Sering".
```

---

## 🧠 How it works

```
User query (CLI or Web)
        │
        ▼
  ┌─────────────────┐
  │ chatbot.chat()  │  ──▶ Gemini decides which tools to call
  └─────────────────┘
        │
        ▼
  ┌─────────────────┐
  │   tools.py      │  ──▶ pandas reads {city}_hype_adjusted_ratings.csv
  │  5 functions:   │
  │  • top          │
  │  • underrated   │
  │  • stats        │
  │  • boroughs     │
  │  • search       │
  └─────────────────┘
        │
        ▼
  ┌─────────────────┐
  │ Gemini writes   │  ──▶ clean, plain-text answer
  │ the final reply │
  └─────────────────┘
```

### The 5 tools

| Tool | What it returns |
|---|---|
| `get_top_restaurants(city, cuisine=None, min_rating=4.0, limit=5)` | Top-rated places, optionally filtered by cuisine and minimum rating |
| `get_underrated_restaurants(city, limit=5)` | Restaurants with the highest positive `hype_residual` |
| `get_city_stats(city)` | Aggregate stats for the city (counts, averages, independence share) |
| `get_borough_breakdown(city)` | Average rating per borough or neighbourhood |
| `search_restaurant(city, name)` | Finds a specific restaurant by name |

### What is `hype_residual`?

> `hype_residual = actual_rating − expected_rating`

`expected_rating` comes from a **HistGradientBoostingRegressor** trained on:

- Review count (log-scaled)
- Price level
- Cuisine
- Borough / grid cell
- Business status

**Interpretation:**

- `> 0.2` → **underrated** (hidden gem) — the rating is higher than the model expects given how few reviews it has
- `≈ 0` → meets expectations
- `< 0` → **overrated** relative to its review count

---

## 🔄 Updating the data

### Scenario A — refresh existing city data

If you re-scrape or re-analyse a city, just overwrite the CSV in `data/processed/`:

```bash
# Re-scrape (needs GOOGLE_MAPS_API_KEY)
python -m src.data_collection.collect_data --city-name amsterdam

# Re-analyse
python -m src.analysis.analyze_underrated --city-name amsterdam
```

**No restart needed.** `tools.load_city_data()` reads the CSV fresh on every query, so the chatbot and web UI pick up the new data immediately.

### Scenario B — add more restaurants manually

Append rows to `data/processed/{city}_hype_adjusted_ratings.csv`, following the existing column schema. The chatbot picks them up on the very next query — no restart required.

Required columns (from `load_city_data`):

```
name, rating, user_ratings_total, price_level, cuisine_detected,
vicinity, hype_residual, is_chain, lat, lon, place_id, website
```

### Scenario C — bump the model

Edit `.env`:

```env
GEMINI_MODEL=gemini-3.6-flash
```

Then restart the process — the Gemini client doesn't cache anything across runs, so the new model takes effect on the next launch.

---

## 🌍 Adding a new city

Three small edits — no other code changes required.

### 1. `src/agent/tools.py` — add to `file_map`

```python
file_map = {
    "london": "london_hype_adjusted_ratings.csv",
    "amsterdam": "amsterdam_hype_adjusted_ratings.csv",
    "dublin": "dublin_hype_adjusted_ratings.csv",
    "new_york": "new_york_hype_adjusted_ratings.csv",
    "miami": "miami_hype_adjusted_ratings.csv",
    "paris": "paris_hype_adjusted_ratings.csv",   # ← new
}
```

### 2. `src/agent/chatbot.py` — update the system prompt and tool descriptions

Find `SYSTEM_PROMPT` and change:

```
with access to real data for London, Amsterdam, Dublin, New York, and Miami
```

to include the new city. Also update the `description` fields on any tool schemas that list the supported cities, so Gemini knows the new city is valid.

### 3. Put the processed CSV in `data/processed/`

```bash
python -m src.analysis.analyze_underrated --city-name paris
```

That's it — ask "What are the best restaurants in Paris?" and it works.

---

## 🔧 Troubleshooting

| Symptom | Fix |
|---|---|
| `404 NOT_FOUND. models/gemini-2.5-flash is no longer available` | Update `GEMINI_MODEL` in `.env` to `gemini-3.6-flash`. |
| `KeyError: 'reviews'` | Your CSV is missing a normalised column — `tools.load_city_data()` handles most cases automatically. If it persists, check the CSV actually has a `user_ratings_total` column. |
| `FileNotFoundError: data/processed/xxx_hype_adjusted_ratings.csv` | Run `python -m src.analysis.analyze_underrated --city-name xxx` first to generate it. |
| `❌ Error: 400 API key not valid` | Your `.env` has a missing or incorrect `GEMINI_API_KEY`. |
| `Direct use of automatic function calling (AFC) ... is not recommended` | This is a harmless warning from the Gemini SDK. Safe to ignore. |
| Web UI loads but the page is blank | Hard-refresh the browser (`Ctrl + Shift + R`) to clear cached assets. |
| PDF is missing the last section | Bump `max_output_tokens` in `report_generator._generate_markdown`. |
| Report is truncated mid-sentence | Same fix as above — the LLM hit its token limit. Increase the limit, or shorten the prompt. |

### Check your CSV columns

```bash
python -c "import pandas as pd; print(pd.read_csv('data/processed/amsterdam_hype_adjusted_ratings.csv').columns.tolist())"
```

Expected columns (order doesn't matter):

```
['place_id','name','types','rating','user_ratings_total','price_level',
 'lat','lon','vicinity','business_status','editorial_summary','website',
 'international_phone_number','cuisine_detected','cuisine_source',
 'top_review_language','top_language_share','n_reviews_fetched',
 'review_language_counts_json','grid_id','log_reviews','cuisine',
 'brand_name_clean','is_chain','type_restaurant','type_cafe','type_bar',
 'type_meal_takeaway','type_meal_delivery','type_bakery','type_night_club',
 'type_store','expected_rating','hype_residual']
```

---

## 🧾 Files cheat-sheet

| File | Purpose | Edit when… |
|---|---|---|
| `src/agent/chatbot.py` | CLI chatbot, Gemini tool definitions, and output formatting | Adding tools, changing the prompt or tone, changing model |
| `src/agent/tools.py` | Data access and aggregation logic | Adding a new tool, adding a city, changing the CSV schema |
| `src/agent/report_generator.py` | Builds the MD and PDF reports | Changing report sections or PDF styling |
| `web_app.py` | Flask web UI | Changing the browser experience |
| `src/analysis/analyze_underrated.py` | Computes `hype_residual` | Changing the ML model or its features |
| `src/data_collection/collect_data.py` | Google Maps scraper | Adding search areas or new cuisine keywords |
| `.env` | Secrets and model name | Rotating API keys, swapping models |
| `requirements.txt` | Python dependencies | Adding a new library |

---

## 🚀 Quick reference

```bash
# One-time setup
pip install -r requirements.txt
# create .env with GEMINI_API_KEY and GEMINI_MODEL

# Chat in terminal
python -m src.agent.chatbot

# Chat in browser
python web_app.py   # then open http://127.0.0.1:5000

# Generate a report
python -m src.agent.report_generator amsterdam both

# Refresh data for a city
python -m src.analysis.analyze_underrated --city-name amsterdam

# Run tests
pytest
```

---

*Last updated: see the git history for this file.*
