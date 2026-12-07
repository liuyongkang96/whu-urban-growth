"""Guard the published annual series against grid and cutoff mismatches."""

import json
import unittest
from pathlib import Path

PUBLIC = Path(__file__).resolve().parents[1] / "public"


class TimelineDataTests(unittest.TestCase):
    def test_annual_series_match_historical_and_future_cutoffs(self):
        timelines = json.loads((PUBLIC / "wuhan-timelines.json").read_text(encoding="utf-8"))
        analysis = json.loads((PUBLIC / "wuhan-analysis.json").read_text(encoding="utf-8"))
        future = json.loads((PUBLIC / "wuhan-future.json").read_text(encoding="utf-8"))
        rows = timelines["rows"]
        self.assertEqual(timelines["evolution_years"], list(range(2010, 2016)))
        self.assertEqual(timelines["tracker_years"], list(range(2016, 2027)))
        self.assertEqual(set(rows), set(analysis))
        for item in future["rows"]:
            key = item["id"]
            self.assertEqual(len(rows[key]["evolution"]), 6)
            self.assertEqual(len(rows[key]["tracker"]), 11)
            self.assertAlmostEqual(rows[key]["evolution"][0], analysis[key]["history"][-1][1], delta=.0001)
            self.assertAlmostEqual(rows[key]["evolution"][-1], analysis[key]["history"][-1][1] + analysis[key]["obs"], delta=.0001)
            self.assertAlmostEqual(rows[key]["tracker"][-1], item["cover_2026"], delta=.0001)


if __name__ == "__main__":
    unittest.main()
