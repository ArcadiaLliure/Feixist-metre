import unittest
import numpy as np
from feixistometre.hypotheses import analysis_frame, adjusted_correlations, partial_vector, MAP_PREDICTORS
from feixistometre.adjusted_story import LABELS, adjusted_story
from feixistometre.generations import (ANCESTRY_LABEL, ANCESTRY_PREDICTOR, PARENT_COLUMNS,
                                     PARENT_SNAPSHOT, SNAPSHOT, ancestry_correlations,
                                     parent_count_probabilities)
import pandas as pd
from feixistometre.story import story_html
from test_hypotheses import fixture

class AdjustedMapsTests(unittest.TestCase):
    def test_partial_removes_confounder(self):
        rng=np.random.default_rng(42)
        z=rng.normal(size=300)
        x=4*z+rng.normal(size=300)
        y=5*z+rng.normal(size=300)
        self.assertGreater(np.corrcoef(x,y)[0,1],.9)
        self.assertLess(abs(partial_vector(x,y,z[:,None])),.15)
        self.assertTrue(np.isnan(partial_vector(x[:7],y[:7],np.eye(7))))
        self.assertTrue(np.isnan(partial_vector(z,y,z[:,None])))

    def test_story_and_common_sample(self):
        e,p,g=fixture()
        d=analysis_frame(e,p)
        d["control"]=np.random.default_rng(1).normal(size=len(d))
        local,global_values=adjusted_correlations(d,g,k=len(d),extra_controls=("control",))
        self.assertEqual(len(local),len(d))
        for col in MAP_PREDICTORS:
            self.assertTrue(np.allclose(local[col],global_values[col]))
        self.assertTrue(np.allclose(local.delta_r,local.pct_born_rest_spain-local.pct_born_abroad))
        payload=adjusted_story(g,local,global_values,scope_label="2025 · 60 anys o més")
        self.assertTrue(all("2025 · 60 anys o més" in item["source"] for item in payload["chapters"]))
        self.assertEqual([x["upper"] for x in payload["chapters"]],[1,1,1,2])
        self.assertEqual(len(payload["geo"]["features"][0]["properties"]["states"]),4)
        self.assertIn("Mediana dels valors locals",story_html(payload))
        self.assertIn("Correlació ajustada",payload["geo"]["features"][0]["properties"]["states"][0]["popup"])

    def test_ancestry_is_fifth_map_and_excludes_g0(self):
        e, p, geo = fixture()
        sample = analysis_frame(e, p)
        estimates = sample[["ine"]].assign(
            pct_g0=95, pct_g1=.5 * sample.vote_pct, pct_g2=.25 * sample.vote_pct,
        )
        estimates.loc[0, "pct_g2"] = np.nan
        ancestry, r, n = ancestry_correlations(
            sample, estimates, geo, 10, True, False, False, (),
        )
        self.assertEqual(n, len(sample) - 1)
        self.assertAlmostEqual(r, 1)
        self.assertNotIn(sample.ine.iloc[0], set(ancestry.ine))
        local, values = adjusted_correlations(sample, geo, k=10)
        before = adjusted_story(geo, local, values)
        story = adjusted_story(
            geo, local.merge(ancestry, on="ine", how="left"),
            {**values, ANCESTRY_PREDICTOR: r},
            labels={**LABELS, ANCESTRY_PREDICTOR: ANCESTRY_LABEL},
            notes={ANCESTRY_PREDICTOR: "2025 · G1+G2. No és una dada censal."},
        )
        self.assertEqual(story["chapters"][:4], before["chapters"])
        self.assertEqual(story["chapters"][4]["name"], ANCESTRY_LABEL)
        self.assertIn("No és una dada censal", story["chapters"][4]["description"])
        states = story["geo"]["features"][0]["properties"]["states"]
        self.assertEqual(states[:4], before["geo"]["features"][0]["properties"]["states"])
        self.assertIsNone(states[4]["value"])
        self.assertIn("No és una dada censal", states[4]["popup"])
        with self.assertRaisesRegex(ValueError, "No hi ha prou municipis"):
            ancestry_correlations(sample, estimates, geo, len(sample), False, False, False, ())

    def test_exact_parent_buckets_match_calibrated_g1(self):
        for rho in (0, .30, 1):
            p = np.array([0, .2, .5, 1])
            zero, one, two = parent_count_probabilities(p, rho)
            np.testing.assert_allclose(zero + one + two, 1)
            np.testing.assert_allclose(one + two, 1 - (rho*(1-p) + (1-rho)*(1-p)**2))
            self.assertTrue(np.all((zero >= 0) & (one >= 0) & (two >= 0)))
        parents = pd.read_csv(PARENT_SNAPSHOT)
        generations = pd.read_csv(SNAPSHOT)
        self.assertListEqual(parents.name_key.tolist(), generations.name_key.tolist())
        np.testing.assert_allclose(parents[PARENT_COLUMNS[1]] + parents[PARENT_COLUMNS[2]],
                                   generations.pct_g1, atol=2e-7, rtol=0)

    def test_parent_selection_uses_exact_bucket(self):
        e, p, geo = fixture()
        sample = analysis_frame(e, p)
        estimates = sample[["ine"]].assign(**{
            PARENT_COLUMNS[0]: 30 - sample.vote_pct,
            PARENT_COLUMNS[1]: sample.vote_pct,
            PARENT_COLUMNS[2]: 2 * sample.vote_pct,
        })
        for option, expected in ((0, -1), (1, 1), (2, 1)):
            _, r, n = ancestry_correlations(sample, estimates, geo, 10, False, False,
                                             False, (), parent_count=option)
            self.assertEqual(n, len(sample))
            self.assertAlmostEqual(r, expected)

if __name__=="__main__":
    unittest.main()
