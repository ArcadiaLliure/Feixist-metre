"""Connect observed demographic scopes to the existing municipal hypothesis engine."""
import numpy as np
import pandas as pd

from .birthplace_series import AGES, YEARS, SHARES, municipal_series
from .demography import SOURCE_YEAR
from .hypotheses import control_matrix, model_sample, partial_vector, pearson

AGE_CONTROLS = {
    "pct_age_20_39": "Població de 20–39 anys (%)",
    "pct_age_40_59": "Població de 40–59 anys (%)",
    "pct_age_60_plus": "Població de 60 anys o més (%)",
}


def scoped_frame(frame, territory, year, age="all"):
    """Keep election and controls fixed; replace only the birthplace percentages."""
    values = municipal_series(territory, year, age)
    columns = ["ine", "population", *SHARES]
    values = values[columns].rename(columns={"population": "birthplace_denominator"})
    result = frame.drop(columns=list(SHARES)).merge(values, on="ine", how="left",
                                                    validate="one_to_one")
    return result.loc[np.isfinite(result[list(SHARES)]).all(axis=1)].reset_index(drop=True)


def compare_scopes(frame, territory, weighted=False, basic=False, counties=False, extras=()):
    """Compare observed ages/years on the intersection of complete-case municipalities."""
    base = model_sample(frame, extras, basic)
    scopes = [(year, "all") for year in YEARS]
    scopes.extend((SOURCE_YEAR, age) for age in AGES if age != "all")
    samples = [(year, age, scoped_frame(base, territory, year, age)) for year, age in scopes]
    common = set(base.ine)
    for _, _, sample in samples:
        common.intersection_update(sample.ine)
    records = []
    for year, age, sample in samples:
        sample = sample.loc[sample.ine.isin(common)].reset_index(drop=True)
        x = sample.pct_born_rest_spain
        y = sample.vote_pct
        weights = sample.weight if weighted else None
        adjusted = (partial_vector(x, y, control_matrix(sample, basic, counties, extras), weights)
                    if len(sample) >= 7 else np.nan)
        records.append({"Any": year, "Edat": AGES[age], "Municipis": len(sample),
                        "Pearson brut": pearson(x, y, weights), "Pearson ajustat": adjusted})
    return pd.DataFrame(records)
