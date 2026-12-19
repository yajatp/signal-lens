"""Grouped-evaluation acceptance checks. Run with Python unittest or pytest."""
import csv
from contextlib import redirect_stderr
import io
import json
import sys
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.evaluate_walks import COLUMNS, ROOT, evaluate, main
from scripts.make_walk_fixture import write_fixture


def load_rows(rows, source="synthetic"):
    csv_io = io.StringIO(newline="")
    writer = csv.writer(csv_io)
    writer.writerow(COLUMNS)
    writer.writerows(rows)
    csv_io.seek(0)
    return evaluate(csv.DictReader(csv_io), source)


def p(key, walk, delta, kind="synthetic", cohort="c"):
    return [key, walk, cohort, kind, -80, -80+delta]


class TestWalks(unittest.TestCase):
    def test_heldout_targets_never_used_to_fit(self):
        orig = [p("a","a",-8), p("b","a",-6), p("c","b",2), p("d","c",4)]
        r = load_rows(orig)
        a = r["walks"][0]
        self.assertEqual((a["n_train"], a["n_test"], a["offset_db"]), (2,2,3))
        orig[0][-1] -= 40
        altered = load_rows(orig)["walks"][0]
        self.assertEqual(a["offset_db"], altered["offset_db"])
        self.assertNotEqual(a["raw"], altered["raw"])
        self.assertGreater(a["corrected"]["mae_db"], a["raw"]["mae_db"])

    def test_known_constant_offset(self):
        a=load_rows([p("a","a",-3),p("b","b",-3)])
        self.assertEqual(a["raw"], {"bias_db":3,"mae_db":3})
        self.assertEqual(a["corrected"], {"bias_db":0,"mae_db":0})

    def test_no_proxies_or_infinite_labels(self):
        rows=[p("a","a",-2),p("b","b",1),p("c","a",20,"probe"),p("d","a",2)]
        rows[-1][-1] = "nan"
        r = load_rows(rows)
        self.assertEqual(r["accepted_rows"],2)
        self.assertEqual(r["exclusions"],{"not_selected_source":1,"invalid_dbm_range":1})

    def test_guardrails(self):
        for bad in ([p("a","same",1),p("b","same",2)],
                    [p("a","x",1),p("a","y",1)],
                    [p("a","x",1),p("b","y",2,cohort="other")]):
            with self.assertRaises(ValueError): load_rows(bad)
        with self.assertRaises(ValueError):
            load_rows([p("a","x",1),p("b","y",2)],"probe")
        with self.assertRaises(ValueError):
            evaluate(csv.DictReader(io.StringIO("x,y\n1,2\n")))

    def test_manual_private_output(self):
        r = load_rows([p("a","my-private-walk",2,"manual_rsrp"),
                       p("b","other-private-walk",-1,"manual_rsrp"),
                       p("c","synthetic-walk",-2)], "manual_rsrp")
        text = json.dumps(r)
        self.assertNotIn("private-walk",text)
        self.assertNotIn("example",r)
        self.assertEqual(r["accepted_rows"],2)
        self.assertEqual(r["excluded_rows"],1)

    def test_field_report_cannot_overwrite_input_or_public_web_files(self):
        with TemporaryDirectory() as temp:
            infile = Path(temp) / "local-pairs.csv"
            body = (",".join(COLUMNS) + "\n" +
                    "1,A,c,manual_rsrp,-75,-78\n2,B,c,manual_rsrp,-80,-83\n")
            infile.write_text(body)
            path = ROOT / "web/data/calibration.json"
            old = path.read_bytes()
            for dest in (infile, path):
                with self.assertRaises(SystemExit) as raised, redirect_stderr(io.StringIO()):
                    main([str(infile), "--source", "manual_rsrp", "--output", str(dest)])
                self.assertEqual(raised.exception.code, 2)
            self.assertEqual(path.read_bytes(), old)
            self.assertEqual(infile.read_text(), body)

    def test_committed_artifacts_reproduce(self):
        s=io.StringIO(newline="")
        write_fixture(s)
        self.assertEqual(s.getvalue(), (ROOT/"data/calibration/synthetic_walks.csv").read_text())
        s.seek(0)
        report=evaluate(csv.DictReader(s))
        self.assertEqual(report,json.loads((ROOT/"web/data/calibration.json").read_text()))
        self.assertEqual(report["walk_count"],4)
        self.assertLess(report["walks_with_lower_mae"],4)

if __name__ == "__main__":
    unittest.main()
