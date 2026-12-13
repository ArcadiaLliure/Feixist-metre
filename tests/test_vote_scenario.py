import unittest

from feixistometre.vote_scenario import vote_scenario


class VoteScenarioTest(unittest.TestCase):
    def test_exact_margins_and_neutral(self):
        row = vote_scenario(1000, 300, 40)
        self.assertAlmostEqual(row["estimates"][2], 30)
        self.assertAlmostEqual(row["estimates"][4], 42)
        self.assertAlmostEqual(row["lower"], 0)
        self.assertAlmostEqual(row["upper"], 75)
        self.assertAlmostEqual(row["weight"], 400)
        for group in row["estimates"]:
            other = (30 - .4 * group) / .6
            self.assertTrue(0 <= other <= 100)

    def test_bounds_limit_assumed_gap(self):
        row = vote_scenario(100, 1, 50)
        self.assertEqual(row["estimates"][0], 0)
        self.assertEqual(row["estimates"][-1], 2)

    def test_full_group(self):
        self.assertEqual(vote_scenario(100, 20, 100)["estimates"], [20] * 5)

    def test_missing_empty_and_invalid(self):
        for case in [(0, 0, 40), (100, 20, 0), (100, 20, float("nan")), (100, 101, 40), (100, 20, 101)]:
            self.assertIsNone(vote_scenario(*case))
