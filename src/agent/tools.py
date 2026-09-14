
import os
import pandas as pd
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "processed"


def load_city_data(city: str = "london") -> pd.DataFrame:
    """Load processed restaurant data for a city and normalize the schema."""
    file_map = {
        "london": "london_hype_adjusted_ratings.csv",
        "amsterdam": "amsterdam_hype_adjusted_ratings.csv",
        "dublin": "dublin_hype_adjusted_ratings.csv",
        "new_york": "new_york_hype_adjusted_ratings.csv",
        "miami": "miami_hype_adjusted_ratings.csv",
    }
    filename = file_map.get(city.lower())
    if not filename:
        raise ValueError(
            f"City '{city}' not supported. Available: {list(file_map.keys())}"
        )

    filepath = DATA_DIR / filename
    if not filepath.exists():
        raise FileNotFoundError(f"Data file not found: {filepath}")

    df = pd.read_csv(filepath)

    # --- Normalize to the schema used below ---
    # reviews <- user_ratings_total
    if "reviews" not in df.columns and "user_ratings_total" in df.columns:
        df["reviews"] = (
            pd.to_numeric(df["user_ratings_total"], errors="coerce")
            .fillna(0)
            .astype(int)
        )

    # price <- price_level (fallback to 1 = budget)
    if "price" not in df.columns:
        if "price_level" in df.columns:
            df["price"] = (
                pd.to_numeric(df["price_level"], errors="coerce")
                .fillna(1)
                .astype(int)
            )
        else:
            df["price"] = 1

    # cuisine <- cuisine_detected_ext | cuisine_detected | cuisine
    if "cuisine" not in df.columns:
        for col in ("cuisine_detected_ext", "cuisine_detected", "cuisine_ext"):
            if col in df.columns:
                df["cuisine"] = df[col].fillna("Unknown").astype(str)
                break
        else:
            df["cuisine"] = "Unknown"

    # cuisine_group always present
    if "cuisine_group" not in df.columns:
        df["cuisine_group"] = df["cuisine"].str.replace("_", " ").str.title()

    # sensible defaults for optional columns
    if "is_chain" not in df.columns:
        df["is_chain"] = 0
    if "hype_residual" not in df.columns:
        df["hype_residual"] = 0.0
    if "borough" not in df.columns:
        df["borough"] = "Unknown"

    # make sure numeric types are correct
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
    df["hype_residual"] = pd.to_numeric(df["hype_residual"], errors="coerce").fillna(0.0)

    return df


def _clean_cuisine_counts(df: pd.DataFrame, top_n: int = 10) -> dict:
    """Cuisine counts excluding 'Unknown' (which dominates the raw data)."""
    mask = ~df["cuisine_group"].astype(str).str.lower().isin(["unknown", "nan", ""])
    counts = df.loc[mask, "cuisine_group"].value_counts().head(top_n)
    return counts.to_dict()


def get_top_restaurants(city: str, cuisine: str = None, min_rating: float = 4.0, limit: int = 5) -> list[dict]:
    """Get top-rated restaurants, optionally filtered by cuisine."""
    df = load_city_data(city)
    result = df[df["rating"] >= min_rating]
    if cuisine:
        result = result[result["cuisine_group"].str.lower() == cuisine.lower()]
    result = result.sort_values("rating", ascending=False).head(limit)
    return result[
        ["name", "cuisine", "rating", "reviews", "price", "vicinity", "hype_residual", "is_chain"]
    ].to_dict("records")


def get_underrated_restaurants(city: str, limit: int = 5) -> list[dict]:
    """Get restaurants with the highest positive hype_residual (most underrated)."""
    df = load_city_data(city)
    result = (
        df[df["hype_residual"] > 0]
        .sort_values("hype_residual", ascending=False)
        .head(limit)
    )
    return result[
        ["name", "cuisine", "rating", "hype_residual", "reviews", "vicinity"]
    ].to_dict("records")


def get_city_stats(city: str) -> dict:
    """Get summary statistics for a city."""
    df = load_city_data(city)
    return {
        "city": city.title(),
        "total_restaurants": len(df),
        "avg_rating": round(float(df["rating"].mean()), 2),
        "avg_reviews": int(df["reviews"].mean()) if len(df) else 0,
        # filter Unknown out of top cuisines
        "top_cuisines": _clean_cuisine_counts(df, top_n=5),
        "boroughs": df["borough"].nunique() if "borough" in df.columns else 0,
        "independent_pct": round((df["is_chain"] == 0).mean() * 100, 1),
        "underrated_count": int((df["hype_residual"] > 0.2).sum()),
    }


def get_borough_breakdown(city: str) -> dict:
    """Get average rating by borough."""
    df = load_city_data(city)
    if "borough" not in df.columns:
        return {}
    result = (
        df.groupby("borough")
        .agg(avg_rating=("rating", "mean"), count=("name", "count"))
        .round(2)
        .sort_values("avg_rating", ascending=False)
    )
    return result.to_dict("index")


def search_restaurant(city: str, name: str) -> list[dict]:
    """Search for a restaurant by name."""
    df = load_city_data(city)
    result = df[df["name"].str.lower().str.contains(name.lower(), na=False)]
    return result[
        ["name", "cuisine", "rating", "reviews", "vicinity", "hype_residual"]
    ].head(5).to_dict("records")