import unittest

import numpy as np
import pandas as pd

from feixistometre.generations import (SCENARIOS, PREDICTORS, SNAPSHOT, METADATA,
                                     pair_any, both_catalonia, shift_probabilities,
                                     estimate_year, calibrate, load_generations,
                                     CENSUS_YEARS)
from feixistometre.demography import read_birthplaces
from feixistometre.generation_lab import generation_frame, scenario_frame, compare_generations, compare_generation_regression
from feixistometre.hypotheses import adjusted_correlations
from feixistometre.adjusted_story import adjusted_story


class GenerationsTests(unittest.TestCase):
    def test_pair_probability(self):
        p = np.array([.2, .5, 1.])
        np.testing.assert_allclose(pair_any(p, 0), 1-(1-p)**2)
        np.testing.assert_allclose(pair_any(p, 1), p)
        v = np.array([[[.65, .25, .1]]])
        np.testing.assert_allclose(both_catalonia(v, 0), .65**2)
        np.testing.assert_allclose(shift_probabilities(v, .4, .2).sum(axis=-1), 1)

    def test_calibration_and_disjoint_estimate(self):
        counts = np.tile([40., 10., 5.], (8,18,1))
        cubes = {year: counts.copy() for year in CENSUS_YEARS}
        totals = {year: np.column_stack([counts.sum(axis=1), counts.sum(axis=(1,2))])
                  for year in CENSUS_YEARS}
        for s in SCENARIOS:
            fit = calibrate(cubes, totals, s)
            self.assertAlmostEqual(fit["calibration_g1_any"], s.parent_any, places=6)
            self.assertAlmostEqual(fit["calibration_g1_rest"], s.parent_any*s.parent_rest_fraction, places=6)
            self.assertAlmostEqual(fit["calibration_g2_any"], s.grand_any, places=6)
            values = estimate_year(cubes, totals, 2025, s, fit)
            np.testing.assert_allclose(values["pct_g012"], values["pct_g0"] + values["pct_g1"] + values["pct_g2"])
            self.assertTrue(np.all(values["pct_g012"] <= 100))
            self.assertTrue(np.all(values["pct_g1"]+values["pct_g2"] <= 100*40/55))

    def test_published_snapshot(self):
        raw = pd.read_csv(SNAPSHOT)
        self.assertEqual(len(raw), 947)
        territory = pd.DataFrame({"ine": raw.index.astype(str).str.zfill(5),
                                  "municipality": raw.name_key})
        data, metadata = load_generations(territory)
        self.assertEqual(data.pct_g0.notna().sum(),947)
        observed = read_birthplaces().dropna(subset=["population"])
        matched = raw.merge(observed, on="name_key", suffixes=("", "_observed"), validate="one_to_one")
        self.assertEqual(len(matched), 947)
        np.testing.assert_allclose(matched.pct_g0, 100*matched.born_rest_spain/matched.population, atol=1e-7)
        for scenario in SCENARIOS:
            suffix = "" if scenario.name=="central" else "_"+scenario.name
            self.assertTrue((matched["pct_g1"+suffix]+matched["pct_g2"+suffix]
                             <= 100*matched.born_catalonia/matched.population+1e-7).all())
        for scenario in SCENARIOS:
            suffix = "" if scenario.name=="central" else "_"+scenario.name
            expected = data.pct_g0 + data["pct_g1"+suffix] + data["pct_g2"+suffix]
            np.testing.assert_allclose(data["pct_g012"+suffix], expected, atol=2e-7)
            for col in PREDICTORS:
                col_s = col if col=="pct_g0" else col+suffix
                actual = np.average(data[col_s], weights=data.population)
                self.assertAlmostEqual(actual, metadata["scenarios"][scenario.name]["aggregate_2025_pct"][col],places=6)
        for col in PREDICTORS:
            self.assertTrue((data[col+"_min"] <= data[col]).all())
            self.assertTrue((data[col] <= data[col+"_max"]).all())

    def test_maps_and_sensitivity_share_electoral_sample(self):
        raw = pd.read_csv(SNAPSHOT).head(40)
        territory = pd.DataFrame({"ine": raw.index.astype(str).str.zfill(5),
                                  "municipality": raw.name_key})
        data, _ = load_generations(territory)
        frame = territory.assign(population=data.population, vote_pct=5+.5*data.pct_g0,
                                 weight=data.population, turnout_pct=70, county_code="01",
                                 pct_born_abroad=np.linspace(1,10,len(data)))
        sample = generation_frame(frame,data,False,())
        self.assertEqual(len(sample),40)
        chosen = scenario_frame(sample,"s1")
        np.testing.assert_array_equal(chosen.pct_g1, sample.pct_g1_s1)
        np.testing.assert_array_equal(chosen.vote_pct,sample.vote_pct)
        table = compare_generations(sample,False,False,False,())
        self.assertEqual(len(table), 20)
        self.assertTrue(table.Municipis.eq(40).all())
        regression = compare_generation_regression(sample,False,False,False,())
        self.assertEqual(len(regression),5)
        self.assertTrue(regression["R²"].between(0,1).all())
        features=[]
        for i,code in enumerate(chosen.ine):
            x,y=i*.01,41
            features.append({"type":"Feature","properties":{"ine":code,"municipality":code,
                            "county":"Test","county_code":"01"},
                            "geometry":{"type":"Polygon","coordinates":[[[x,y],[x+.001,y],[x+.001,y+.001],[x,y]]]}})
        geo={"type":"FeatureCollection","features":features}
        local, global_values = adjusted_correlations(chosen,geo,k=20,predictors=PREDICTORS)
        self.assertEqual(set(global_values),set(PREDICTORS))
        self.assertNotIn("delta_r",local)
        story = adjusted_story(geo,local,global_values,scope_label="Estimació",labels=PREDICTORS)
        self.assertEqual(len(story["chapters"]),4)
        self.assertTrue(all(c["upper"]==1 for c in story["chapters"]))
        self.assertTrue(all("Estimació" in c["source"] for c in story["chapters"]))


if __name__ == "__main__":
    unittest.main()
