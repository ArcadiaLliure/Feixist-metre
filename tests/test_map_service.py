import unittest
import pandas as pd
from feixistometre.geography import normalize_municipal_geography
from feixistometre.map_service import choropleth, NO_DATA

def feature(code, x):
    return {"type":"Feature","properties":{"CODIMUNI":code},"geometry":{"type":"Polygon",
            "coordinates":[[[x,41.0],[x+.01,41.0],[x+.01,41.01],[x,41.01],[x,41.0]]]}}

class MapServiceTest(unittest.TestCase):
    def setUp(self):
        self.t = pd.DataFrame([{"ine":"08001","municipality":"A","county_code":"01","county":"X"},
                               {"ine":"08002","municipality":"B","county_code":"02","county":"Y"}])
        self.raw = {"type":"FeatureCollection","features":[feature("080018",1),feature("080023",2)]}
        self.geo = normalize_municipal_geography(self.raw,self.t)

    def test_missing_and_duplicate_geometries(self):
        for fs in ([self.raw["features"][0]],self.raw["features"]+[self.raw["features"][0]]):
            with self.assertRaises(ValueError):
                normalize_municipal_geography({"features":fs},self.t)

    def test_missing_votes_and_filter(self):
        s = pd.DataFrame([{"ine":"08001","score":20.0,"available":True},
                          {"ine":"08002","score":float("nan"),"available":False}])
        obj, upper = choropleth(self.geo,s,"municipis")
        self.assertEqual(upper,20)
        self.assertEqual(obj["features"][0]["properties"]["fill"],"#000000")
        self.assertEqual(obj["features"][1]["properties"]["fill"],NO_DATA)
        obj, upper = choropleth(self.geo,s,"municipis",False,"01")
        self.assertEqual(len(obj["features"]),1)
        self.assertEqual(upper,100)
        self.assertEqual(obj["features"][0]["properties"]["fill"],"#cccccc")

    def test_county_scale(self):
        geo={"features":[{"type":"Feature","properties":{"county_code":"01","county":"X"},"geometry":self.geo["features"][0]["geometry"]}]}
        s=pd.DataFrame([{"county_code":"01","map_score":10.0,"observed":1,"expected":1}])
        obj,upper=choropleth(geo,s,"comarques")
        self.assertEqual(upper,10)
        self.assertEqual(obj["features"][0]["properties"]["label"],"01 · X")
