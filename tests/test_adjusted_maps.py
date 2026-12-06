import unittest
import numpy as np
from feixistometre.hypotheses import analysis_frame, adjusted_correlations, partial_vector, MAP_PREDICTORS
from feixistometre.adjusted_story import adjusted_story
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

if __name__=="__main__":
    unittest.main()
