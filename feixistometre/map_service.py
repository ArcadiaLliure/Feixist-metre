"""Reusable electoral map service, independent of Streamlit and Folium."""
import pandas as pd
from .elections import aggregate

LEVEL_KEYS = {"comarques": "county_code", "municipis": "ine"}
NO_DATA = "#a8b9c8"

def indicator(municipal_data, territory, selected, denominator="valid"):
    return aggregate(municipal_data, territory, selected, denominator)

def choropleth(geography, scores, level, relative=True, county_code=None):
    """Return enriched GeoJSON and scale; optionally filter to a county."""
    key = LEVEL_KEYS[level]
    lookup = scores.set_index(key).to_dict("index")
    chosen = [f for f in geography["features"]
              if county_code is None or f["properties"]["county_code"] == county_code]
    if not chosen:
        raise ValueError("No hi ha geometries per a la selecció")
    score_key = "map_score" if level == "comarques" else "score"
    # The scale is consistent across the selected territorial level.
    maximum = scores[score_key].max()
    upper = (max(0.0, float(maximum)) if pd.notna(maximum) else 0.0) if relative else 100.0
    features = []
    for f in chosen:
        p = dict(f["properties"])
        code = p[key]
        row = lookup[code]
        score = row[score_key]
        available = pd.notna(score)
        v = (round(255 * (1 - min(1, max(0, float(score) / upper)))) if upper > 0 else 255) if available else None
        p.update(fill=f"#{v:02x}{v:02x}{v:02x}" if available else NO_DATA,
                 score=f"{score:.2f}%" if available else "Sense dades completes",
                 coverage=(f"{row['observed']}/{row['expected']}" if level == "comarques"
                           else ("1/1" if row["available"] else "0/1")),
                 label=code + " · " + p["county" if level == "comarques" else "municipality"])
        features.append({"type": "Feature", "properties": p, "geometry": f["geometry"]})
    return {"type": "FeatureCollection", "features": features}, upper
