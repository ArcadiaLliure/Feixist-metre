"""Official municipal birthplaces; independent of the electoral service and UI."""
from pathlib import Path
import re
import unicodedata

import pandas as pd

SOURCE_URL = "https://www.idescat.cat/pub/?id=censph&n=293"
SOURCE_YEAR = 2025
SOURCE_FILE = Path(__file__).resolve().parents[1] / "data/demography/censph-293-296-mun-2025.csv"
CATEGORIES = {"Catalunya": "born_catalonia", "resta d'Espanya": "born_rest_spain",
              "estranger": "born_abroad", "total": "population"}
INDICATORS = {
    "Catalanòmetre": ("born_catalonia", "Nascuts a Catalunya"),
    "Espanyòmetre": ("born_rest_spain", "Nascuts a la resta d'Espanya"),
    "Estranjòmetre": ("born_abroad", "Nascuts a l'estranger"),
}

def name_key(name):
    """Normalize typographical variants and postposed articles; no fuzzy matching."""
    name = unicodedata.normalize("NFC", str(name)).casefold().strip()
    name = name.replace("’", "'").replace("‘", "'")
    match = re.fullmatch(r"(.+),\s*(el|la|els|les|es|l')", name)
    if match:
        base, article = match.groups()
        name = article + ("" if article == "l'" else " ") + base
    name = " ".join(name.split())
    # Explicit municipality renamings reported by the official catalogue comparison.
    aliases = {
        "castell d'aro, platja d'aro i s'agaró": "castell-platja d'aro",
        "masarac i vilarnadal": "masarac",
        "palamós i sant joan": "palamós",
        "la bisbal de montsant": "la bisbal de falset",
        "les piles": "les piles de gaià",
    }
    return aliases.get(name, name)

def read_birthplaces(path=SOURCE_FILE):
    raw = pd.read_csv(path, sep=";", encoding="utf-8-sig", dtype=str)
    required = {"any", "municipi", "lloc de naixement", "concepte", "estat", "valor"}
    if not required.issubset(raw.columns):
        raise ValueError("Format Idescat desconegut")
    if "sexe" in raw.columns:
        raw = raw.loc[raw["sexe"].eq("total")]
    rows = raw.loc[raw["any"].eq(str(SOURCE_YEAR)) &
                   raw["concepte"].eq("població") &
                   raw["lloc de naixement"].isin(CATEGORIES)].copy()
    rows = rows.loc[~rows["municipi"].eq("Catalunya")]
    rows["category"] = rows["lloc de naixement"].map(CATEGORIES)
    rows["value"] = pd.to_numeric(rows["valor"], errors="coerce")
    if rows.empty or rows.duplicated(["municipi", "category"]).any():
        raise ValueError("Registres demogràfics absents o duplicats")
    d = rows.pivot(index="municipi", columns="category", values="value").reset_index()
    d = d.reindex(columns=["municipi", *CATEGORIES.values()])
    d.columns.name = None
    counts = list(CATEGORIES.values())
    valid = d[counts].notna().all(axis=1) & d[counts].ge(0).all(axis=1)
    valid &= d["population"].gt(0)
    # Official counts may be independently rounded; keep the published denominator.
    valid &= d[list(CATEGORIES.values())[:3]].sum(axis=1).sub(d.population).abs().le(6)
    d.loc[~valid, counts] = float("nan")
    d["name_key"] = d["municipi"].map(name_key)
    if d["name_key"].duplicated().any():
        raise ValueError("Noms municipals ambigus a la font")
    return d

def municipal_birthplaces(territory, source=SOURCE_FILE):
    d = read_birthplaces(source)
    t = territory.copy()
    t["name_key"] = t["municipality"].map(name_key)
    if t["name_key"].duplicated().any():
        raise ValueError("Noms municipals ambigus al catàleg")
    unmatched = sorted(set(d.loc[d.population.notna(), "name_key"]) - set(t.name_key))
    result = t.merge(d.drop(columns="municipi"), on="name_key", how="left",
                     validate="one_to_one").drop(columns="name_key")
    result["available"] = result["population"].notna()
    for column, _ in INDICATORS.values():
        result["pct_" + column] = 100 * result[column] / result["population"]
    return result, unmatched

def birthplace_indicator(data, name):
    column, _ = INDICATORS[name]
    return data.assign(score=data["pct_" + column])
