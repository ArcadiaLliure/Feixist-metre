"""Build the four map states over a single GeoJSON feature collection."""
from pathlib import Path
from html import escape
import json
import pandas as pd

from .demography import INDICATORS
from .map_service import choropleth
from .map_ui import electoral_popup, number

ORDER = ("Feixistòmetre", "Espanyòmetre", "Catalanòmetre", "Estranjòmetre")

def build_story(geo, territory, election_scores, population, denominator="valid",
                relative=True, county_code=None, selected=(), election_label=""):
    """Serialise geometry once, with per-municipality states for each chapter."""
    empty = territory.assign(score=float("nan"), available=False)
    electoral = election_scores if election_scores is not None else empty
    demo = population if population is not None else empty
    specs = []
    features = {}
    for idx, name in enumerate(ORDER):
        if idx == 0:
            scores = electoral
            column, label = "group_votes", "Vots a les candidatures seleccionades"
            base = denominator
            source = election_label or "Sense dades electorals"
        else:
            column, label = INDICATORS[name]
            scores = demo.assign(score=demo["pct_" + column]) if population is not None else empty
            base = "population"
            source = "Idescat · Cens anual de població 2025"
        layer, upper = choropleth(geo, scores, "municipis", relative if idx == 0 else False, county_code)
        lookup = scores.set_index("ine").to_dict("index")
        for f in layer["features"]:
            p = f["properties"]
            key = p["ine"]
            row = lookup[key]
            if idx == 0:
                features[key] = {"type": "Feature", "geometry": f["geometry"],
                                 "properties": {"ine": key, "municipality": p["municipality"],
                                                "county": p["county"], "county_code": p["county_code"], "states": []}}
                popup = electoral_popup(row, p["score"])
            else:
                heading = escape(str(p["municipality"]))
                popup = f"<h3 style='margin:0 0 8px'>{heading}</h3>"
                if row["available"]:
                    popup += (f"<div>{escape(label)}: <b>{number(row[column])}</b></div>"
                              f"<div>Població total: {number(row['population'])}</div>"
                              f"<div style='margin-top:8px;font-size:20px'><b>{escape(p['score'])}</b></div>")
                else:
                    popup += "<div>Sense dades demogràfiques</div>"
            valid = row["available"] and pd.notna(row["score"])
            features[key]["properties"]["states"].append(
                {"fill": p["fill"], "score": p["score"], "popup": popup,
                 "count": int(row[column]) if valid else None,
                 "total": int(row[base]) if valid else None})
        observed = scores.loc[scores["available"] & scores["score"].notna()]
        if county_code is not None:
            observed = observed.loc[observed.county_code.eq(county_code)]
        count = int(observed[column].sum()) if column in observed else None
        total = observed[base].sum() if base in observed else 0
        specs.append({"name": name, "label": label, "source": source, "upper": upper,
                      "count": count, "percent": float(100*count/total) if count is not None and total else None,
                      "selected": list(selected) if idx == 0 else [],
                      "available": len(observed), "description": (
                        "Percentatge de vots a les candidatures seleccionades." if idx == 0 else
                        "Percentatge sobre la població total segons el lloc de naixement, no la nacionalitat ni la identitat lingüística.")})
    return {"chapters": specs, "geo": {"type": "FeatureCollection", "features": list(features.values())}}

def story_html(payload):
    template = (Path(__file__).parent / "story.html").read_text(encoding="utf-8")
    # Keep user-supplied strings from terminating the script element.
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return template.replace("__STORY_DATA__", encoded, 1)
