import unittest

import numpy as np
import pandas as pd

from feixistometre.birthplace_series import (AGES, COUNTS, YEARS, age_structure,
                                            municipal_series, read_series)
from feixistometre.birthplace_lab import compare_scopes, scoped_frame
from feixistometre.demography import read_birthplaces
from feixistometre.hypotheses import adjusted_correlations, regression


class BirthplaceSeriesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.observed = read_birthplaces().dropna(subset=["population"]).reset_index(drop=True)
        cls.territory = cls.observed.rename(columns={"municipi": "municipality"}).copy()
        cls.territory["ine"] = cls.territory.index.astype(str).str.zfill(5)
        cls.frame = cls.territory[["ine", "population"]].copy()
        for col in COUNTS[:-1]:
            cls.frame["pct_" + col] = 100 * cls.observed[col] / cls.observed.population
        cls.frame["vote_pct"] = 5 + .6 * cls.frame.pct_born_rest_spain
        cls.frame["weight"] = cls.frame.population
        cls.frame["turnout_pct"] = 70 + np.sin(np.arange(len(cls.frame)))
        cls.frame["county_code"] = "01"

    def test_latest_counts_match_existing_source(self):
        latest = read_series(2025)
        matched = self.observed.merge(latest, on="name_key", suffixes=("_old", "_new"),
                                      validate="one_to_one")
        self.assertEqual(len(matched), 947)
        for count in COUNTS:
            np.testing.assert_array_equal(matched[count + "_old"], matched[count + "_new"])

    def test_historical_coverage_and_missing_not_zero(self):
        for year in YEARS:
            data = read_series(year)
            self.assertEqual(len(data), 947)
            self.assertEqual(data.population.notna().sum(), 946 if year == 2001 else 947)
        canonja = read_series(2001).set_index("name_key").loc["la canonja"]
        self.assertTrue(pd.isna(canonja.population))
        self.assertTrue(pd.isna(canonja.pct_born_rest_spain))

    def test_age_percentages_and_zero_denominator(self):
        for age in list(AGES)[1:]:
            data = read_series(2025, age)
            self.assertEqual(len(data), 947)
            valid = data.dropna(subset=["population"])
            self.assertTrue(valid.pct_born_rest_spain.between(0, 100).all())
            np.testing.assert_allclose(valid.pct_born_rest_spain,
                                       100 * valid.born_rest_spain / valid.population)
        self.assertEqual(read_series(2025, "0_19").population.isna().sum(), 1)

    def test_scope_preserves_election_and_current_population(self):
        scope = scoped_frame(self.frame, self.territory, 2025, "0_19")
        self.assertEqual(len(scope), 946)
        original = self.frame.set_index("ine").loc[scope.ine]
        for col in ("vote_pct", "weight", "population"):
            np.testing.assert_array_equal(scope[col], original[col])
        series = municipal_series(self.territory, 2025, "0_19").set_index("ine")
        np.testing.assert_array_equal(scope.birthplace_denominator, series.loc[scope.ine].population)
        self.assertNotEqual(scope.pct_born_rest_spain.mean(), original.pct_born_rest_spain.mean())

    def test_age_structure_and_comparison(self):
        age = age_structure(self.territory)
        full = self.frame.merge(age, on="ine", validate="one_to_one")
        result = compare_scopes(full, self.territory, True, True, False,
                                ("pct_age_60_plus",))
        self.assertEqual(len(result), 11)
        self.assertEqual(result.Municipis.nunique(), 1)
        self.assertGreaterEqual(result.Municipis.min(), 945)
        self.assertTrue(result["Pearson brut"].between(-1, 1).all())
        self.assertTrue(result["Pearson ajustat"].between(-1, 1).all())

    def test_existing_regression_and_map_accept_selected_scope(self):
        scoped = scoped_frame(self.frame, self.territory, 2011)
        table, _, r2 = regression(scoped, weighted=True, controls=True)
        self.assertTrue(0 <= r2 <= 1)
        self.assertIn("pct_born_rest_spain", table.index)
        sample = scoped.iloc[:12].copy()
        features = []
        for i, code in enumerate(sample.ine):
            x, y = i * .01, 41
            features.append({"type": "Feature", "properties": {"ine": code},
                             "geometry": {"type": "Polygon", "coordinates": [[
                                 [x, y], [x+.001, y], [x+.001, y+.001], [x, y]]]}})
        local, global_values = adjusted_correlations(sample, {"features": features}, k=10)
        self.assertEqual(len(local), 12)
        self.assertIn("pct_born_rest_spain", global_values)
        self.assertIn("delta_r", local)


if __name__ == "__main__":
    unittest.main()
