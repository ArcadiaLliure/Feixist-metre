import unittest
import numpy as np
import pandas as pd
from feixistometre.hypotheses import (with_difference, correlation_color, correlation_geojson,
                                     analysis_frame, add_density, model_sample, regression, residual_moran)
from feixistometre.controls import load_controls, parse_batch
from feixistometre.ine_controls import parse_table
from test_hypotheses import fixture
import xml.etree.ElementTree as ET

class ControlTests(unittest.TestCase):
    def test_difference_scale(self):
        local=pd.DataFrame({"pct_born_rest_spain":[1.,-.8,np.nan],"pct_born_abroad":[-1.,.2,.3]})
        delta=with_difference(local).delta_r
        self.assertAlmostEqual(delta.iloc[0],2)
        self.assertAlmostEqual(delta.iloc[1],-1)
        self.assertTrue(np.isnan(delta.iloc[2]))
        self.assertEqual(correlation_color(2,2),"#b2182b")
        self.assertEqual(correlation_color(-2,2),"#2166ac")
        self.assertEqual(correlation_color(0,2),"#f7f7f7")

    def test_adjusted_sample(self):
        e,p,g=fixture()
        d=add_density(analysis_frame(e,p),g)
        self.assertTrue(np.isfinite(d.log_density).all())
        d["control"]=np.random.default_rng(3).normal(size=len(d))
        d.loc[0,"control"]=np.nan
        sample=model_sample(d,["control"])
        self.assertEqual(len(sample),39)
        table,contrast,r2=regression(sample,extra_controls=["control"])
        self.assertIn("control",table.index)
        self.assertTrue(np.isfinite(residual_moran(sample,g,extra_controls=["control"])))

    def test_ine_territorial_units(self):
        f=pd.DataFrame({"Unidades territoriales":["08001 Abrera","0800101 Distrito","08001 Abrera","08001 Abrera"],
             "Periodo":["2024","2024","2023","2024"],
             "Indicadores de renta media y mediana":["Renta neta media por persona"]*3+["Renta neta media por hogar"],
             "Total":["15.948","999","999","40.605"]})
        d=parse_table(f,{"08001"},["ine_net_income_person","ine_net_income_household"])
        self.assertEqual(d.loc["08001","ine_net_income_person"],15948)
        self.assertEqual(d.loc["08001","ine_net_income_household"],40605)

    def test_snapshot_if_available(self):
        frame,meta=load_controls()
        if not meta:
            self.skipTest("Instantània no disponible")
        self.assertEqual(len(frame),947)
        self.assertEqual(frame.ine.nunique(),947)
        self.assertNotIn("idescat_f401",meta)
        for key,m in meta.items():
            self.assertEqual(int(frame[key].notna().sum()),m["coverage"],key)

if __name__=="__main__":
    unittest.main()
