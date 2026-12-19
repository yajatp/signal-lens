"""The fixture represents an invented street network, not phone observations."""
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

from app.coverage.atlas import _clipped_interval, _sample_route, build_atlas, prediction

BACKEND = Path(__file__).resolve().parents[1]


class FieldAtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.atlas = build_atlas()
        cls.scenario = cls.atlas["scenario"]
        cls.points = {p["id"]: p for p in cls.atlas["samples"]}
        cls.landmarks = {l["id"]: cls.points[l["sample_id"]]
                         for l in cls.scenario["landmarks"]}

    def test_committed_data_matches_documented_command(self):
        p = subprocess.run([sys.executable, "-m", "scripts.build_atlas", "--check"],
                           cwd=BACKEND, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        on_disk = json.loads((BACKEND.parent / "web/data/atlas.json").read_text())
        self.assertEqual(self.atlas, on_disk)

    def test_grid_is_complete_and_labelled_synthetic(self):
        self.assertEqual(len(self.points), len(self.atlas["samples"]))
        self.assertEqual(sum(p["kind"] == "grid" for p in self.points.values()), 19*15)
        self.assertIn("Synthetic", self.scenario["source"])
        self.assertNotIn("latitude", self.scenario)

    def test_landmarks_exercise_supported_and_unknown_states(self):
        plaza, depot, ridge, gap = (self.landmarks[i] for i in
                                   ("plaza", "arcade", "ridge", "gap"))
        self.assertEqual(plaza["obstruction_count"], 0)
        self.assertGreater(depot["obstruction_count"], 0)
        self.assertLess(depot["predicted_dbm"], plaza["predicted_dbm"])
        self.assertGreater(ridge["terrain_penalty_db"], 0)
        self.assertEqual(gap["status"], "terrain_unknown")
        self.assertIsNone(gap["predicted_dbm"])
        self.assertIsNone(gap["terrain_penalty_db"])
        self.assertIsNone(gap["obstruction_count"])
        self.assertIsNone(gap["obstruction_penalty_db"])
        self.assertEqual(prediction(80,320)["status"],"at_transmitter")
        self.assertIsNone(prediction(80,320)["predicted_dbm"])
        self.assertTrue(any(p["ground_m"] is None for p in gap["profile"]))
        self.assertEqual(prediction(215,290)["status"], "indoor_unmodeled")
        self.assertIsNone(prediction(215,290)["predicted_dbm"])

    def test_budget_and_terrain_profile_reconcile_for_all_valid_samples(self):
        for p in (s for s in self.points.values() if s["predicted_dbm"] is not None):
            self.assertEqual(p["status"], "modeled")
            self.assertAlmostEqual(p["baseline_dbm"]-p["obstruction_penalty_db"]
                                   -p["terrain_penalty_db"], p["predicted_dbm"], delta=.16)
            self.assertLessEqual(p["sensitivity_low_dbm"], p["predicted_dbm"])
            self.assertGreaterEqual(p["sensitivity_high_dbm"], p["predicted_dbm"])
            self.assertEqual(len(set(p["obstruction_ids"])), p["obstruction_count"])
            profile = p["profile"]
            self.assertEqual(profile[0]["distance_m"], 0)
            self.assertEqual(profile[-1]["distance_m"], p["tower_distance_m"])
            self.assertAlmostEqual(profile[0]["ray_m"],
                                   p["ground_m"]+p["receiver_height_m"], delta=.02)
            self.assertEqual(sorted(v["distance_m"] for v in profile),
                             [v["distance_m"] for v in profile])

    def test_routes_compare_same_endpoints_and_weight_traversed_distance(self):
        a,b=self.atlas["routes"]
        self.assertEqual((a["points"][0],a["points"][-1]),(b["points"][0],b["points"][-1]))
        self.assertNotEqual(a["points"], b["points"])
        self.assertGreater(a["summary"]["weak_pct"], b["summary"]["weak_pct"])
        for r in (a,b):
            rows=[self.points[i] for i in r["sample_ids"]]
            s=r["summary"]
            known=[i for i in rows if i["predicted_dbm"] is not None]
            weak=[i for i in known if i["predicted_dbm"] < s["threshold_dbm"]]
            self.assertEqual(len(set(i["id"] for i in rows)),len(rows))
            self.assertTrue(all(i["kind"]=="route" and 0<i["segment_length_m"]<=20 for i in rows))
            self.assertAlmostEqual(sum(i["segment_length_m"] for i in rows),s["length_m"],delta=.05)
            self.assertAlmostEqual(sum(i["segment_length_m"] for i in weak),s["weak_m"],delta=.05)
            self.assertEqual(s["modeled_m"]+s["unknown_m"],s["length_m"])
            self.assertEqual(self.points[s["worst_sample_id"]]["predicted_dbm"],s["worst_dbm"])

    def test_route_unknown_length_never_counts_as_clear_or_weak(self):
        gap = dict(id="unsurveyed",name="Missing patch",points=[[5,500],[35,500]])
        r,_ = _sample_route(gap,-90,20)
        s=r["summary"]
        self.assertEqual((s["modeled_m"],s["unknown_m"],s["weak_m"]),(0,30,0))
        self.assertIsNone(s["worst_dbm"])
        self.assertIsNone(s["weak_pct"])
        self.assertIsNone(s["worst_sample_id"])

    def test_invalid_input_and_rectangle_edge_cases(self):
        for pair in ((True,20),(None,100),("5",3),(math.nan,0),(721,1),(-.01,5),(1,561)):
            with self.assertRaises(ValueError):
                prediction(*pair)
        rect=(1.,1.,2.,2.)
        self.assertEqual(_clipped_interval(0,1.5,4,0,rect),(.25,.5))
        self.assertIsNone(_clipped_interval(0,1,4,0,rect)) # coincident with outer edge
        self.assertIsNone(_clipped_interval(0,0,1,1,rect)) # touches only one corner


if __name__ == "__main__":
    unittest.main()
