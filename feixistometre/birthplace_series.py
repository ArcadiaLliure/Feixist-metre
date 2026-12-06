"""Idescat CENSPH 535: observed municipal birthplace counts by age and year."""
from pathlib import Path
import argparse
import logging

import numpy as np
import pandas as pd

from .demography import name_key, SOURCE_YEAR

SOURCE_URL = "https://www.idescat.cat/pub/?id=censph&n=535"
SOURCE_DIR = Path(__file__).resolve().parents[1] / "data/demography"
YEARS = (2001, 2011, 2021, 2022, 2023, 2024, 2025)
AGES = {"all": "Totes les edats", "0_19": "0–19 anys", "20_39": "20–39 anys",
        "40_59": "40–59 anys", "60_plus": "60 anys o més"}
COUNTS = ("born_catalonia", "born_rest_spain", "born_abroad", "population")
SHARES = tuple("pct_" + col for col in COUNTS[:-1])
CATEGORIES = dict(zip(("Cataluña", "resto de España", "extranjero", "total"), COUNTS))
AGE_BANDS = {"all": ["total"]}
for start, key in ((0, "0_19"), (20, "20_39"), (40, "40_59"), (60, "60_plus")):
    AGE_BANDS[key] = [f"de {age} a {age + 4} años"
                      for age in range(start, 85 if start == 60 else start + 20, 5)]
AGE_BANDS["60_plus"].append("85 años o más")
LOG = logging.getLogger(__name__)


def build_snapshot(source, destination=SOURCE_DIR):
    """Reduce the official export, retaining published totals and complete age sums.

    No imputation: a missing underlying cell makes the whole group unavailable.
    """
    raw = pd.read_csv(source, sep=";", encoding="utf-8-sig", dtype=str)
    required = {"año", "municipio", "edad", "lugar de nacimiento", "sexo",
                "concepto", "estado", "valor"}
    if not required.issubset(raw):
        raise ValueError("Format desconegut de CENSPH 535")
    raw = raw.loc[raw["sexo"].eq("total") & raw["concepto"].eq("población")
                  & raw["municipio"].ne("Catalunya")].copy()
    raw["year"] = pd.to_numeric(raw["año"], errors="raise")
    raw["name_key"] = raw["municipio"].map(name_key)
    raw["category"] = raw["lugar de nacimiento"].map(CATEGORIES)
    raw["count"] = pd.to_numeric(raw["valor"], errors="coerce").where(raw["estado"].isna())
    if set(raw.year) != set(YEARS) or raw.category.isna().any():
        raise ValueError("Anys o categories inesperats a CENSPH 535")
    if raw.duplicated(["year", "name_key", "edad", "category"]).any():
        raise ValueError("Duplicats municipals a CENSPH 535")
    if not raw["count"].dropna().ge(0).all():
        raise ValueError("Recomptes negatius a CENSPH 535")
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for year in YEARS:
        annual = raw.loc[raw.year.eq(year)]
        if annual.name_key.nunique() != 947:
            raise ValueError(f"Cobertura municipal inesperada: {year}")
        # Historical totals and the latest four broad age groups.
        groups = AGES if year == SOURCE_YEAR else ("all",)
        result = pd.DataFrame(index=sorted(annual.name_key.unique()))
        result.index.name = "name_key"
        for age in groups:
            bands = AGE_BANDS[age]
            cells = annual.loc[annual.edad.isin(bands)]
            pivot = cells.pivot(index="name_key", columns=["category", "edad"], values="count")
            for col in COUNTS:
                values = pivot.reindex(columns=pd.MultiIndex.from_product([[col], bands]))
                result[f"{age}_{col}"] = values.sum(axis=1, min_count=len(bands))
        path = destination / f"censph-535-{year}.csv"
        result.to_csv(path, float_format="%.0f")
        LOG.info("CENSPH 535 %s: %s municipis", year, len(result))


def read_series(year, age="all", directory=SOURCE_DIR):
    if year not in YEARS or age not in AGES or (year != SOURCE_YEAR and age != "all"):
        raise ValueError("Any o franja d'edat no disponible")
    path = Path(directory) / f"censph-535-{year}.csv"
    columns = {f"{age}_{col}": col for col in COUNTS}
    data = pd.read_csv(path, dtype={"name_key": str}, usecols=["name_key", *columns])
    data = data.rename(columns=columns)
    if data.name_key.duplicated().any() or data.name_key.isna().any():
        raise ValueError(f"Claus municipals invàlides: {path.name}")
    values = data[list(COUNTS)]
    valid = (np.isfinite(values).all(axis=1) & values.ge(0).all(axis=1)
             & data.population.gt(0))
    # Rounding is independent in the published five-year cells (see demography.py).
    valid &= data[list(COUNTS[:-1])].sum(axis=1).sub(data.population).abs().le(6 * len(AGE_BANDS[age]))
    valid &= data[list(COUNTS[:-1])].le(data.population, axis=0).all(axis=1)
    data.loc[~valid, list(COUNTS)] = np.nan
    for col in COUNTS[:-1]:
        data["pct_" + col] = 100 * data[col] / data.population
    return data


def municipal_series(territory, year, age="all", directory=SOURCE_DIR):
    """Resolve the source's names once against the existing INE-keyed catalogue."""
    data = read_series(year, age, directory)
    keys = territory[["ine", "municipality"]].copy()
    keys["name_key"] = keys.municipality.map(name_key)
    return keys.merge(data, on="name_key", how="left", validate="one_to_one").drop(columns="name_key")


def age_structure(population, directory=SOURCE_DIR):
    """Latest age shares, with 0–19 as the omitted reference in any model."""
    totals = population[["ine", "population"]]
    result = totals[["ine"]].copy()
    for age in ("20_39", "40_59", "60_plus"):
        ages = municipal_series(population, SOURCE_YEAR, age, directory)
        counts = totals.merge(ages[["ine", "population"]], on="ine", suffixes=("", "_age"))
        result[f"pct_age_{age}"] = 100 * counts.population_age / counts.population
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="CSV original CENSPH 535 en castellà")
    parser.add_argument("--destination", type=Path, default=SOURCE_DIR)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    build_snapshot(args.source, args.destination)
