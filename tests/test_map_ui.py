import unittest
from feixistometre.map_ui import electoral_popup, party_color, municipal_map

class PopupTests(unittest.TestCase):
    def test_popup(self):
        html = electoral_popup({"municipality":"Cabanes", "available":True,
                                "party:PP":15, "party:VOX":20, "party:<X>":0}, "58.90%")
        self.assertIn("58.90%", html)
        self.assertIn(party_color("VOX"), html)
        self.assertIn(party_color("PP"), html)
        self.assertLess(html.index(">VOX<"), html.index(">PP<"))
        self.assertIn("&lt;X&gt;", html)
        self.assertNotIn("1/1", html)
        self.assertNotIn("Cobertura", html)

    def test_missing(self):
        self.assertIn("Sense dades electorals", electoral_popup(
            {"municipality":"Cabanes", "available":False}, "Sense dades"))

    def test_map_html(self):
        feature = {"type":"Feature", "properties":{"fill":"#aaaaaa","label":"Cabanes",
                    "score":"58.90%", "popup_html":"<b>VOX</b>"},
                    "geometry":{"type":"Polygon","coordinates":[[[2,41],[3,41],[3,42],[2,41]]]}}
        result = municipal_map({"type":"FeatureCollection","features":[feature]}, "Electoral", True)
        html = result.get_root().render()
        self.assertIn("scrollWheelZoom", html)
        self.assertIn("popup_html", html)
        self.assertNotIn("CartoDB", html)

if __name__ == "__main__":
    unittest.main()
