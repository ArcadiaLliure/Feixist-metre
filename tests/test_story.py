import unittest
import pandas as pd
from feixistometre.story import build_story, story_html, ORDER
from feixistometre.demography import name_key

def fixture():
    territory = pd.DataFrame([{"ine":"17030","municipality":"Cabanes","county_code":"02","county":"Alt Empordà"}])
    geometry = {"type":"FeatureCollection","features":[{
        "type":"Feature","properties":territory.iloc[0].to_dict(),
        "geometry":{"type":"Polygon","coordinates":[[[2.9,42.2],[3,42.2],[3,42.3],[2.9,42.3],[2.9,42.2]]]}
    }]}
    election = territory.assign(score=60.,available=True,group_votes=60,valid=100)
    election["party:VOX"] = 40
    election["party:PP"] = 20
    population = territory.assign(available=True,population=100,born_rest_spain=15,born_catalonia=65,born_abroad=20,
                                  pct_born_rest_spain=15.,pct_born_catalonia=65.,pct_born_abroad=20.)
    return geometry, territory, election, population

class StoryTests(unittest.TestCase):
    def test_one_geometry_four_states(self):
        story=build_story(*fixture(), selected=["VOX","PP"], relative=False)
        self.assertEqual(tuple(c["name"] for c in story["chapters"]),ORDER)
        self.assertEqual(len(story["geo"]["features"]),1)
        states=story["geo"]["features"][0]["properties"]["states"]
        self.assertEqual([x["score"] for x in states],["60.00%","15.00%","65.00%","20.00%"])
        self.assertIn("VOX",states[0]["popup"])
        self.assertNotIn("Cobertura",states[0]["popup"])
        self.assertIn("15",states[1]["popup"])
        self.assertIn("IntersectionObserver",story_html(story))

    def test_missing_data(self):
        geo,territory,_,_=fixture()
        story=build_story(geo,territory,None,None)
        self.assertEqual([c["percent"] for c in story["chapters"]],[None]*4)
        self.assertEqual(len(story["geo"]["features"][0]["properties"]["states"]),4)
        story_html(story)

    def test_aliases(self):
        pairs=[("Bòrdes, es","Es Bòrdes"),("Castell d'Aro, Platja d'Aro i s'Agaró","Castell-Platja d'Aro"),
               ("la Bisbal de Montsant","la Bisbal de Falset"),("les Piles","les Piles de Gaià"),
               ("Masarac i Vilarnadal","Masarac"),("Palamós i Sant Joan","Palamós")]
        for a,b in pairs:
            self.assertEqual(name_key(a),name_key(b))
