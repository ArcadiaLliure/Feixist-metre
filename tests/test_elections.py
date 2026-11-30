import unittest
import pandas as pd
from feixistometre.elections import read_election, municipal, aggregate

class ElectionTests(unittest.TestCase):
    def setUp(self):
        rows=[]
        for ine, votes in [("08001",[10,25,0]),("08002",[25,60,5])]:
            total=sum(votes)+3
            for p,v in zip(["VOX","ERC","ALHORA"],votes):
                rows.append(dict(ine=ine,municipality=ine,election="2026",party=p,votes=v,census=100,turnout=total,blank=2,null=1,source_url="test"))
        self.raw=pd.DataFrame(rows).to_csv(index=False).encode()
    def test_all_parties(self):
        m=municipal(read_election(self.raw),"2026")
        self.assertIn("party:ALHORA",m)
        self.assertEqual(m["party:ALHORA"].sum(),5)
    def test_weighted(self):
        m=municipal(read_election(self.raw),"2026")
        t=pd.DataFrame(dict(ine=["08001","08002"],municipality=["A","B"],county_code=["01","01"],county=["C","C"]))
        _,c=aggregate(m,t,["VOX"])
        self.assertAlmostEqual(c.score.iloc[0],100*35/(35+90+4))
    def test_incomplete(self):
        m=municipal(read_election(self.raw),"2026").iloc[:1]
        t=pd.DataFrame(dict(ine=["08001","08002"],municipality=["A","B"],county_code=["01","01"],county=["C","C"]))
        _,c=aggregate(m,t,["VOX"])
        self.assertTrue(pd.isna(c.map_score.iloc[0]))

if __name__=="__main__":
    unittest.main()
