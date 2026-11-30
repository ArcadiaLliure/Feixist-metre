from pathlib import Path
import json
import pandas as pd
import requests
from shapely.geometry import shape, mapping

DATA = Path(__file__).resolve().parents[1] / "data"
BASE = "https://analisi.transparenciacatalunya.cat/resource/"
MUNICIPAL_URL = BASE + "5ryy-c5zw.json"
COUNTY_URL = BASE + "aasi-gwnd.geojson"
COUNTY_EXPORT = "https://analisi.transparenciacatalunya.cat/api/v3/views/aasi-gwnd/query.geojson?accessType=DOWNLOAD"

def fetch(url, params=None):
    r = requests.get(url, params=params, timeout=(12,90))
    r.raise_for_status()
    return r.json()

def normalize_territory(rows):
    d = pd.DataFrame(rows)
    d.columns = d.columns.str.lower()
    d = d[["codimuni","nommuni","codicomar","nomcomar"]].copy()
    d.columns = ["official_code","municipality","county_code","county"]
    s = d.official_code.astype(str).str.strip()
    if not s.str.fullmatch(r"\d{5,6}").all():
        raise ValueError("Codis municipals invàlids")
    d["ine"] = s.str[:5]
    d["county_code"] = d.county_code.astype(str).str.zfill(2)
    if d.ine.duplicated().any() or len(d) != 947 or d[["municipality","county"]].isna().any().any():
        raise ValueError("Catàleg municipal incomplet o invàlid")
    return d[["ine","municipality","county_code","county"]]

def load_territory():
    local = DATA / "municipis.csv"
    rows = pd.read_csv(local, dtype=str).to_dict("records") if local.exists() else fetch(MUNICIPAL_URL, {"$select":"codimuni,nommuni,codicomar,nomcomar","$limit":2000})
    return normalize_territory(rows)

def load_geography(territory):
    local = DATA / "comarques.geojson"
    if local.exists():
        obj = json.loads(local.read_text(encoding="utf8"))
    else:
        try:
            obj = fetch(COUNTY_URL, {"$limit":1000})
        except (requests.RequestException, ValueError):
            obj = fetch(COUNTY_EXPORT)
    features = []
    for f in obj["features"]:
        p = {k.lower():v for k,v in f["properties"].items()}
        geom = shape(f["geometry"])
        if geom.is_empty or not (-1 < geom.bounds[0] < 5 and 39 < geom.bounds[1] < 44):
            raise ValueError("Geometria no vàlida o no WGS84")
        features.append({"type":"Feature","properties":{"county_code":str(p["codicomar"]).zfill(2),"county":p["nomcomar"]},"geometry":mapping(geom.simplify(0.0005,preserve_topology=True))})
    codes = [f["properties"]["county_code"] for f in features]
    if len(codes)!=43 or set(codes)!=set(territory.county_code):
        raise ValueError("Cartografia comarcal incompleta")
    return {"type":"FeatureCollection","features":features}

# The catalogue and polygons originate from the official municipal boundary data.
MUNICIPAL_GEOMETRY_URL = BASE + "5ryy-c5zw.geojson"
MUNICIPAL_MAP_URL = "https://analisi.transparenciacatalunya.cat/api/v3/views/mxiy-fthq/query.geojson?accessType=DOWNLOAD"

def normalize_municipal_geography(obj, territory):
    """Match every polygon to the official INE key; never join by name."""
    catalog = territory.set_index("ine").to_dict("index")
    features, seen = [], set()
    for f in obj["features"]:
        p = {k.lower(): v for k, v in f["properties"].items()}
        code = str(p["codimuni"]).strip()
        if len(code) not in (5, 6) or not code.isdigit():
            raise ValueError("Codi de geometria municipal invàlid: " + code)
        ine = code[:5]
        if ine not in catalog or ine in seen:
            raise ValueError("Geometria municipal desconeguda o duplicada: " + ine)
        geom = shape(f["geometry"])
        if (geom.is_empty or geom.geom_type not in ("Polygon", "MultiPolygon")
                or not geom.is_valid or not (-1 < geom.bounds[0] < 5 and 39 < geom.bounds[1] < 44)):
            raise ValueError("Geometria municipal invàlida: " + ine)
        geom = geom.simplify(0.00015, preserve_topology=True)
        features.append({"type": "Feature", "properties": {"ine": ine, **catalog[ine]},
                         "geometry": mapping(geom)})
        seen.add(ine)
    if seen != set(catalog):
        raise ValueError("Cartografia municipal incompleta")
    return {"type": "FeatureCollection", "features": features}

def load_municipal_geography(territory):
    local = DATA / "municipis.geojson"
    if local.exists():
        return normalize_municipal_geography(json.loads(local.read_text(encoding="utf8")), territory)
    errors = []
    for url, params in [(MUNICIPAL_GEOMETRY_URL, {"$limit": 2000}), (MUNICIPAL_MAP_URL, None)]:
        try:
            return normalize_municipal_geography(fetch(url, params), territory)
        except (requests.RequestException, ValueError, KeyError, TypeError) as e:
            errors.append(str(e))
    raise ValueError("No s'ha pogut obtenir la cartografia municipal: " + " | ".join(errors))
