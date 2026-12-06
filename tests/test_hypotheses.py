import unittest
import numpy as np
import pandas as pd
from feixistometre.hypotheses import (analysis_frame, pearson, global_correlations, regression,
                                     local_correlations, correlation_color, correlation_geojson)

def fixture():
    rng=np.random.default_rng(42)
    n=40
    codes=[f"17{i:03}" for i in range(n)]
    s=rng.uniform(5,35,n)
    e=rng.uniform(4,30,n)
    y=4+.75*s-.25*e+rng.normal(0,.1,n)
    denom=np.arange(100,100+n)
    territory=pd.DataFrame({"ine":codes,"municipality":codes,"county":"Test","county_code":"01"})
    election=territory.assign(score=y,group_votes=y*denom/100,valid=denom,turnout=denom,census=2*denom)
    population=territory.assign(population=1000,pct_born_rest_spain=s,pct_born_abroad=e)
    features=[]
    for i,code in enumerate(codes):
        lon=1+i*.01
        features.append({"type":"Feature","properties":{"ine":code,"municipality":code,"county":"Test","county_code":"01"},
            "geometry":{"type":"Polygon","coordinates":[[[lon,41],[lon+.005,41],[lon+.005,41.005],[lon,41.005],[lon,41]]]}})
    return election,population,{"type":"FeatureCollection","features":features}

class HypothesisTests(unittest.TestCase):
    def test_complete_case_and_weight(self):
        e,p,g=fixture()
        p.loc[0,"pct_born_abroad"]=np.nan
        e.loc[1,"valid"]=0
        frame=analysis_frame(e,p)
        self.assertEqual(len(frame),38)
        self.assertTrue((frame.weight>0).all())
        self.assertEqual(len(global_correlations(frame)),2)
        self.assertEqual(len(analysis_frame(e,p,"census")),39)

    def test_correlation(self):
        self.assertAlmostEqual(pearson([1,2,3],[2,4,6]),1)
        self.assertAlmostEqual(pearson([1,2,3],[6,4,2],[1,5,2]),-1)
        self.assertTrue(np.isnan(pearson([1,1,1],[1,2,3])))
        self.assertEqual(correlation_color(-1),"#2166ac")
        self.assertEqual(correlation_color(0),"#f7f7f7")
        self.assertEqual(correlation_color(1),"#b2182b")

    def test_regression_and_contrast(self):
        e,p,g=fixture()
        d=analysis_frame(e,p)
        for weighted in [False,True]:
            table,contrast,r2=regression(d,weighted)
            self.assertAlmostEqual(table.loc["pct_born_rest_spain","coeficient"],.75,delta=.03)
            self.assertAlmostEqual(table.loc["pct_born_abroad","coeficient"],-.25,delta=.03)
            self.assertAlmostEqual(contrast["estimate"],1,delta=.05)
            self.assertGreater(r2,.99)

    def test_local_and_map(self):
        e,p,g=fixture()
        p.loc[0,"pct_born_abroad"]=np.nan
        d=analysis_frame(e,p)
        local=local_correlations(d,g,k=10)
        self.assertEqual(len(local),39)
        self.assertTrue(local.n.eq(10).all())
        self.assertTrue(local.radius_km.gt(0).all())
        self.assertTrue(local.pct_born_rest_spain.between(-1,1).all())
        result=correlation_geojson(g,local,"pct_born_rest_spain")
        self.assertEqual(len(result["features"]),40)
        self.assertEqual(result["features"][0]["properties"]["fill"],"#a8b9c8")
        self.assertTrue(result["features"][0]["properties"]["r"].startswith("Sense dades"))
        # When the window contains every observation, local equals global Pearson.
        all_local=local_correlations(d,g,k=len(d),weighted=True)
        self.assertTrue(np.allclose(all_local.pct_born_rest_spain,
                          pearson(d.pct_born_rest_spain,d.vote_pct,d.weight)))

if __name__=="__main__":
    unittest.main()
