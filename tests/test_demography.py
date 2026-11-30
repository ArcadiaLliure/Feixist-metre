import tempfile
import unittest
from pathlib import Path

import pandas as pd

from feixistometre.demography import municipal_birthplaces, birthplace_indicator, read_birthplaces

class DemographyTests(unittest.TestCase):
    def test_total_sex_and_missing_municipalities(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.csv"
            path.write_text(
                "any;municipi;sexe;lloc de naixement;concepte;estat;valor\n"
                "2025;Vendrell, el;total;Catalunya;població;;51\n"
                "2025;Vendrell, el;total;resta d'Espanya;població;;30\n"
                "2025;Vendrell, el;total;estranger;població;;18\n"
                "2025;Vendrell, el;total;total;població;;100\n"
                "2025;Vendrell, el;homes;Catalunya;població;;27\n"
                "2025;Catalunya;total;total;població;;1000\n",
                encoding="utf-8",
            )
            territory = pd.DataFrame({"ine":["43163","08019"],
                "municipality":["el Vendrell","Barcelona"],
                "county_code":["12","13"],"county":["Baix Penedès","Barcelonès"]})
            data, unmatched = municipal_birthplaces(territory, path)
            self.assertEqual(unmatched, [])
            self.assertEqual(data.available.tolist(), [True, False])
            self.assertEqual(birthplace_indicator(data, "Espanyòmetre").score.iloc[0], 30)
            self.assertEqual(birthplace_indicator(data, "Catalanòmetre").score.iloc[0], 51)
            self.assertEqual(birthplace_indicator(data, "Estranjòmetre").score.iloc[0], 18)
            self.assertTrue(pd.isna(data.pct_born_abroad.iloc[1]))

    def test_uploaded_2025_source(self):
        data = read_birthplaces()
        available = data.dropna(subset=["population"])
        self.assertEqual(len(available), 947)
        self.assertEqual(int(available.population.sum()), 8124126)
        self.assertEqual(int(available.born_catalonia.sum()), 4987842)
        self.assertEqual(int(available.born_rest_spain.sum()), 1097269)
        self.assertEqual(int(available.born_abroad.sum()), 2039015)
        self.assertTrue((available.born_catalonia + available.born_rest_spain
                         + available.born_abroad == available.population).all())
        self.assertEqual(int(available.loc[available.municipi.eq("Barcelona"), "population"].iloc[0]), 1713247)

if __name__ == "__main__":
    unittest.main()
