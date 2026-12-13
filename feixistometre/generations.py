"""Synthetic municipal ancestry model; no linked families or electoral inputs."""
from dataclasses import dataclass
from pathlib import Path
import argparse
import json
import logging

import numpy as np
import pandas as pd
from scipy.optimize import least_squares, brentq

from .birthplace_series import CATEGORIES, COUNTS, SOURCE_DIR
from .demography import name_key

CED_URL = "https://ced.cat/wp-content/uploads/2024/02/PUB_Cat40_CED_web_v3-1.pdf#page=16"
MODEL_YEAR = 2025
CALIBRATION_YEAR = 2021
SNAPSHOT = SOURCE_DIR / "generations-2025.csv"
METADATA = SOURCE_DIR / "generations-2025.json"
PARENT_SNAPSHOT = SOURCE_DIR / "parent-counts-2025.csv"
PARENT_COLUMNS = {n: f"pct_parents_{n}_rest_spain" for n in range(3)}
AGE_LABELS = [f"de {a} a {a+4} años" for a in range(0, 85, 5)] + ["85 años o más"]
AGE_MIDPOINTS = np.arange(2, 88, 5)
CENSUS_YEARS = (2001, 2011, 2021, 2022, 2023, 2024, 2025)
ANCESTRY_PREDICTOR = "pct_ascendents_resta_espanya"
ANCESTRY_LABEL = "Ascendents de la resta d’Espanya (estimació)"
PREDICTORS = {
    "pct_g0": "G0 · Nascuts a la resta d'Espanya (observat)",
    "pct_g1": "G1 · Almenys un progenitor (estimació)",
    "pct_g2": "G2 · Almenys un avi, pares nascuts a Catalunya (estimació)",
    "pct_g012": "G0 + G1 + G2 (estimació)",
}
LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Scenario:
    name: str
    gap: int
    homogamy: float
    prior: float
    parent_any: float
    parent_rest_fraction: float
    grand_any: float


# The central targets are approximate proportions of the total population in 2021,
# derived from CED (2024), p.16. Alternatives are sensitivity assumptions, not CIs.
SCENARIOS = (
    Scenario("central", 30, .30, 100, .658-.359, .742, .75-.658),
    Scenario("s1", 25, .15, 50, .294, .722, .072),
    Scenario("s2", 35, .45, 200, .304, .762, .112),
    Scenario("s3", 25, .45, 200, .299, .742, .112),
    Scenario("s4", 35, .15, 50, .299, .742, .072),
)


def load_cohorts(source):
    """Return all municipal five-year counts and official all-age denominators."""
    raw = pd.read_csv(source, sep=";", encoding="utf-8-sig", dtype=str)
    raw = raw.loc[raw.sexo.eq("total") & raw.concepto.eq("población")
                  & raw.municipio.ne("Catalunya")].copy()
    raw["year"] = pd.to_numeric(raw["año"], errors="raise")
    raw["name_key"] = raw.municipio.map(name_key)
    raw["category"] = raw["lugar de nacimiento"].map(CATEGORIES)
    raw["count"] = pd.to_numeric(raw.valor, errors="coerce").where(raw.estado.isna())
    if raw.category.isna().any() or raw.duplicated(["year", "name_key", "edad", "category"]).any():
        raise ValueError("Categories desconegudes o duplicats a CENSPH 535")
    keys = sorted(raw.name_key.unique())
    if len(keys) != 947 or set(raw.year) != set(CENSUS_YEARS):
        raise ValueError("Cobertura municipal o temporal inesperada")
    cubes, totals = {}, {}
    for year in CENSUS_YEARS:
        annual = raw.loc[raw.year.eq(year)]
        cells = annual.pivot(index="name_key", columns=["edad", "category"], values="count")
        cells = cells.reindex(keys)
        cubes[year] = cells.reindex(columns=pd.MultiIndex.from_product(
            [AGE_LABELS, COUNTS[:3]])).to_numpy(float).reshape(len(keys), len(AGE_LABELS), 3)
        totals[year] = cells.reindex(columns=pd.MultiIndex.from_product(
            [["total"], COUNTS])).to_numpy(float)
    for year in (CALIBRATION_YEAR, MODEL_YEAR):
        if not np.isfinite(cubes[year]).all() or not np.isfinite(totals[year]).all():
            raise ValueError(f"Dades incompletes de {year}")
        if (cubes[year] < 0).any() or (totals[year] < 0).any() or (totals[year][:, 3] <= 0).any():
            raise ValueError(f"Recomptes invàlids de {year}")
        if not np.allclose(cubes[year].sum(axis=1), totals[year][:, :3], atol=6*len(AGE_LABELS), rtol=0):
            raise ValueError(f"Totals per edat incoherents de {year}")
    return keys, cubes, totals


def ancestor_proxies(cubes, year, gap, prior, generation):
    """Use observed cohort nearest the descendant's birth, not a family record.

    Earliest available snapshot is 2001; ages 85+ share the final open interval.
    Missing/local small cohorts shrink toward the corresponding Catalonia cohort.
    """
    slices = []
    years = [y for y in CENSUS_YEARS if y <= year]
    for age in AGE_MIDPOINTS:
        descendant_birth = year - age - (generation - 1) * gap
        ancestor_birth = descendant_birth - gap
        observed_year = min(years, key=lambda y: (abs(y-descendant_birth), y))
        age_index = min(17, max(0, (observed_year-ancestor_birth)//5))
        counts = cubes[observed_year][:, age_index, :]
        valid = np.isfinite(counts).all(axis=1) & (counts >= 0).all(axis=1)
        safe = np.where(valid[:, None], counts, 0)
        regional = safe.sum(axis=0) + 1  # positive prior even for rare categories
        regional /= regional.sum()
        probability = (safe + prior*regional) / (safe.sum(axis=1, keepdims=True)+prior)
        slices.append(probability)
    return np.stack(slices, axis=1)


def shift_probabilities(p, rest_shift, foreign_shift):
    multiplier = np.exp(np.array([0., rest_shift, foreign_shift]))
    shifted = p * multiplier
    return shifted / shifted.sum(axis=-1, keepdims=True)


def pair_any(p, rho):
    """P(at least one category), mixture of independent and same-category pairing."""
    return 1 - (rho*(1-p) + (1-rho)*(1-p)**2)


def parent_count_probabilities(p, rho):
    """Probabilities of exactly 0, 1 or 2 parents in the target category."""
    p = np.asarray(p, dtype=float)
    independent = 1 - rho
    return (rho*(1-p) + independent*(1-p)**2,
            2*independent*p*(1-p),
            rho*p + independent*p**2)


def parent_count_estimates(cubes, totals, year, scenario, fit):
    """Aggregate modeled G1 composition over Catalonia-born resident cohorts."""
    weights = native_weights(cubes, totals, year)
    population = totals[year][:, 3]
    parents = shift_probabilities(
        ancestor_proxies(cubes, year, scenario.gap, scenario.prior, 1),
        fit["parent_rest_shift"], fit["parent_foreign_shift"],
    )
    return {col: 100*(weights*prob).sum(axis=1)/population
            for col, prob in zip(PARENT_COLUMNS.values(),
                                 parent_count_probabilities(parents[..., 1], scenario.homogamy))}


def both_catalonia(p, rho):
    return rho*p[..., 0] + (1-rho)*p[..., 0]**2


def native_weights(cubes, totals, year):
    native_age = cubes[year][..., 0]
    native_all = totals[year][:, 0]
    # Preserve published totals; distribute native residents across age cells.
    age_sum = native_age.sum(axis=1, keepdims=True)
    if ((age_sum[:, 0] == 0) & (native_all > 0)).any():
        raise ValueError("Sense distribució per edat de nascuts a Catalunya")
    return np.divide(native_age, age_sum, out=np.zeros_like(native_age), where=age_sum>0)*native_all[:, None]


def calibrate(cubes, totals, scenario):
    weights = native_weights(cubes, totals, CALIBRATION_YEAR)
    population = totals[CALIBRATION_YEAR][:, 3].sum()
    def overall(prob):
        return float((weights*prob).sum()/population)
    parents = ancestor_proxies(cubes, CALIBRATION_YEAR, scenario.gap, scenario.prior, 1)
    grandparents = ancestor_proxies(cubes, CALIBRATION_YEAR, scenario.gap, scenario.prior, 2)
    target_rest = scenario.parent_any * scenario.parent_rest_fraction
    def residual(shifts):
        p = shift_probabilities(parents, *shifts)
        return [overall(1-both_catalonia(p, scenario.homogamy))-scenario.parent_any,
                overall(pair_any(p[..., 1], scenario.homogamy))-target_rest]
    fitted = least_squares(residual, np.zeros(2), bounds=(-12, 12), xtol=1e-11, ftol=1e-11, gtol=1e-11)
    if np.max(np.abs(residual(fitted.x))) > 1e-7:
        raise ValueError(f"Calibratge G1 no convergent: {scenario.name}")
    p = shift_probabilities(parents, *fitted.x)
    both = both_catalonia(p, scenario.homogamy)
    def grand_out(shift):
        g = shift_probabilities(grandparents, shift, shift)
        return overall(both*(1-both_catalonia(g, scenario.homogamy)**2))
    grand_shift = brentq(lambda shift: grand_out(shift)-scenario.grand_any, -12, 12)
    return {"parent_rest_shift": float(fitted.x[0]), "parent_foreign_shift": float(fitted.x[1]),
            "grand_shift": grand_shift, "calibration_g1_any": overall(1-both),
            "calibration_g1_rest": overall(pair_any(p[..., 1], scenario.homogamy)),
            "calibration_g2_any": grand_out(grand_shift)}


def estimate_year(cubes, totals, year, scenario, fit):
    weights = native_weights(cubes, totals, year)
    population = totals[year][:, 3]
    parents = shift_probabilities(
        ancestor_proxies(cubes, year, scenario.gap, scenario.prior, 1),
        fit["parent_rest_shift"], fit["parent_foreign_shift"])
    grandparents = shift_probabilities(
        ancestor_proxies(cubes, year, scenario.gap, scenario.prior, 2),
        fit["grand_shift"], fit["grand_shift"])
    g1 = pair_any(parents[..., 1], scenario.homogamy)
    # P(both parents Catalonia) × P(any of four grandparents rest Spain).
    # The two grandparent pairs are independent conditional on the proxy.
    g2 = both_catalonia(parents, scenario.homogamy) * (
        1-(1-pair_any(grandparents[..., 1], scenario.homogamy))**2)
    g0_pct = 100*totals[year][:, 1]/population
    g1_pct = 100*(weights*g1).sum(axis=1)/population
    g2_pct = 100*(weights*g2).sum(axis=1)/population
    cumulative = g0_pct+g1_pct+g2_pct
    if not np.isfinite(cumulative).all() or (cumulative > 100+1e-8).any() or (g1_pct<0).any() or (g2_pct<0).any():
        raise ValueError(f"Estimacions fora de domini: {scenario.name}")
    return {"pct_g0": g0_pct, "pct_g1": g1_pct, "pct_g2": g2_pct, "pct_g012": cumulative}


def build_snapshot(source, destination=SOURCE_DIR):
    keys, cubes, totals = load_cohorts(source)
    output = pd.DataFrame({"name_key": keys, "population": totals[MODEL_YEAR][:, 3].astype(int)})
    metadata = {"year": MODEL_YEAR, "calibration_year": CALIBRATION_YEAR, "source": CED_URL,
                "method": "cohort-proxy-v1", "scenarios": {}}
    parent_output = pd.DataFrame({"name_key": keys})
    for scenario in SCENARIOS:
        fit = calibrate(cubes, totals, scenario)
        values = estimate_year(cubes, totals, MODEL_YEAR, scenario, fit)
        if scenario.name == "central":
            for col, data in parent_count_estimates(cubes, totals, MODEL_YEAR, scenario, fit).items():
                parent_output[col] = data
        for col, data in values.items():
            if scenario.name == "central":
                output[col] = data
            elif col != "pct_g0":
                output[f"{col}_{scenario.name}"] = data
        aggregate = {col: float(np.average(data, weights=output.population)) for col,data in values.items()}
        metadata["scenarios"][scenario.name] = {**vars(scenario), **fit, "aggregate_2025_pct": aggregate}
        LOG.info("%s: %s", scenario.name, aggregate)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    output.to_csv(destination/SNAPSHOT.name, index=False, float_format="%.7f")
    parent_output.to_csv(destination/PARENT_SNAPSHOT.name, index=False, float_format="%.7f")
    (destination/METADATA.name).write_text(json.dumps(metadata, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return output, metadata


def load_generations(territory, path=SNAPSHOT, metadata_path=METADATA):
    data = pd.read_csv(path, dtype={"name_key": str})
    metadata = json.loads(Path(metadata_path).read_text(encoding="utf-8"))
    if metadata.get("method") != "cohort-proxy-v1" or metadata.get("year") != MODEL_YEAR:
        raise ValueError("Versió desconeguda de l'estimació generacional")
    expected = ["name_key", "population", *PREDICTORS]
    expected += [f"{col}_{s.name}" for s in SCENARIOS[1:] for col in PREDICTORS if col!="pct_g0"]
    if set(expected) != set(data.columns) or len(data)!=947 or data.name_key.duplicated().any():
        raise ValueError("Instantània generacional incompleta o duplicada")
    for col in PREDICTORS:
        options = [col] + ([f"{col}_{s.name}" for s in SCENARIOS[1:]] if col!="pct_g0" else [])
        if not data[options].apply(lambda v:v.between(0,100)).all().all():
            raise ValueError("Percentatges generacionals invàlids")
        data[col+"_min"] = data[options].min(axis=1)
        data[col+"_max"] = data[options].max(axis=1)
    keys = territory[["ine", "municipality"]].copy()
    keys["name_key"] = keys.municipality.map(name_key)
    return keys.merge(data, on="name_key", how="left", validate="one_to_one").drop(columns="name_key"), metadata


def load_parent_counts(territory, path=PARENT_SNAPSHOT):
    """Join the central snapshot to official municipal keys without imputing."""
    data = pd.read_csv(path, dtype={"name_key": str})
    cols = list(PARENT_COLUMNS.values())
    if (set(data.columns) != {"name_key", *cols} or len(data) != 947
            or data.name_key.isna().any() or data.name_key.duplicated().any()
            or not data[cols].apply(lambda v: v.between(0, 100)).all().all()
            or data[cols].sum(axis=1).gt(100 + 1e-6).any()):
        raise ValueError("Instantània de progenitors incompleta o invàlida.")
    keys = territory[["ine", "municipality"]].copy()
    keys["name_key"] = keys.municipality.map(name_key)
    return keys[["ine", "name_key"]].merge(
        data, on="name_key", how="left", validate="one_to_one",
    ).drop(columns="name_key")


def ancestry_correlations(sample, estimates, geo, k, weighted, basic, counties, extras,
                          parent_count=None):
    """Correlate central G1+G2 or exactly N parents with active map settings."""
    from .hypotheses import adjusted_correlations

    if parent_count is None:
        target = estimates[["ine"]].assign(
            **{ANCESTRY_PREDICTOR: estimates["pct_g1"] + estimates["pct_g2"]},
        )
    else:
        col = PARENT_COLUMNS[parent_count]
        target = estimates[["ine", col]].rename(columns={col: ANCESTRY_PREDICTOR})
    joined = sample.merge(target, on="ine", how="left", validate="one_to_one")
    mapped = {feature["properties"]["ine"] for feature in geo["features"]}
    joined = joined.loc[joined[ANCESTRY_PREDICTOR].between(0, 100) & joined.ine.isin(mapped)]
    if len(joined) < k:
        raise ValueError("No hi ha prou municipis amb estimació per a la finestra seleccionada.")
    local, global_values = adjusted_correlations(
        joined, geo, k, weighted, basic, counties, extras,
        predictors=(ANCESTRY_PREDICTOR,),
    )
    return local[["ine", ANCESTRY_PREDICTOR]], global_values[ANCESTRY_PREDICTOR], len(joined)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--destination", type=Path, default=SOURCE_DIR)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    build_snapshot(args.source, args.destination)
