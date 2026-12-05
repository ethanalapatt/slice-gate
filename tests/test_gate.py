import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from slicegate.analyze import evaluate, radius
from slicegate.inputs import Dataset, Pair, pair_files
from slicegate.policy import load, parse_policy
from slicegate.report import render

HEADER = ("id", "label", "probability", "region")


def csv_file(path, records, header=HEADER):
    with path.open("w", encoding="utf-8", newline="") as file:
        w = csv.writer(file)
        w.writerow(header)
        w.writerows(records)


class PairingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = Path(self.tmp.name)
        self.a, self.b = p / "a.csv", p / "b.csv"

    def test_joins_shuffled_rows_and_columns_with_hashes(self):
        csv_file(self.a, [("a", 1, .5, "west"), ("b", 0, .2, "east")])
        csv_file(self.b, [("east", "b", .3, 0), ("west", "a", .6, 1)],
                 ("region", "id", "probability", "label"))
        data = pair_files(self.a, self.b)
        self.assertEqual(data.columns, ("region",))
        self.assertEqual(data.pairs, (Pair(1, .5, .6, ("west",)), Pair(0, .2, .3, ("east",))))
        self.assertEqual(data.baseline_sha256, hashlib.sha256(self.a.read_bytes()).hexdigest())

    def test_duplicate_and_blank_ids(self):
        for first in ("", "x"):
            with self.subTest(first=first):
                csv_file(self.a, [(first, 1, .6, "east"), ("x", 0, .4, "east")])
                csv_file(self.b, [("x", 0, .4, "east")])
                with self.assertRaisesRegex(ValueError, "blank or duplicate id"):
                    pair_files(self.a, self.b)

    def test_missing_pairs_do_not_get_silently_dropped(self):
        csv_file(self.a, [("x", 1, .6, "east")])
        csv_file(self.b, [("z", 1, .6, "east")])
        with self.assertRaisesRegex(ValueError, r"1 baseline-only, 1 candidate-only"):
            pair_files(self.a, self.b)

    def test_metadata_and_label_mismatch(self):
        for label, region in ((0, "east"), (1, "west")):
            with self.subTest(label=label, region=region):
                csv_file(self.a, [("x", 1, .6, "east")])
                csv_file(self.b, [("x", label, .7, region)])
                with self.assertRaisesRegex(ValueError, "label or metadata differs"):
                    pair_files(self.a, self.b)

    def test_bad_scores_and_labels_fail_closed(self):
        for label, p in ((2, .2), (1, "NaN"), (1, "inf"), (1, "-.1"), (1, "1.1"), (1, "abc")):
            with self.subTest(label=label, p=p):
                csv_file(self.a, [("x", label, p, "east")])
                csv_file(self.b, [("x", 1, .7, "east")])
                with self.assertRaises(ValueError):
                    pair_files(self.a, self.b)

    def test_header_and_width_errors(self):
        cases = [(("id", "label", "probability", "region", "id"), ("x", 1, .7, "east", "y")),
                 (("id", "label", "region"), ("x", 1, "east")),
                 (HEADER, ("x", 1, .7))]
        for head, row in cases:
            with self.subTest(head=head):
                csv_file(self.a, [row], head)
                csv_file(self.b, [("x", 1, .7, "east")])
                with self.assertRaises(ValueError):
                    pair_files(self.a, self.b)

    def test_disallows_missing_metadata(self):
        csv_file(self.a, [("x", 1, .6, "")])
        csv_file(self.b, [("x", 1, .7, "")])
        with self.assertRaisesRegex(ValueError, "metadata values"):
            pair_files(self.a, self.b)

    def test_disallows_different_metadata_columns(self):
        csv_file(self.a, [("x", 1, .6, "east")])
        csv_file(self.b, [("x", 1, .7, "east")], ("id", "label", "probability", "zone"))
        with self.assertRaisesRegex(ValueError, "metadata column sets"):
            pair_files(self.a, self.b)

    def test_error_does_not_echo_input_id(self):
        csv_file(self.a, [("identifier-PRIVATE", 1, .6, "east")])
        csv_file(self.b, [("identifier-PRIVATE", 0, .7, "east")])
        with self.assertRaises(ValueError) as e:
            pair_files(self.a, self.b)
        self.assertNotIn("identifier-PRIVATE", str(e.exception))


class PolicyTests(unittest.TestCase):
    def test_inheritance_and_scope_override(self):
        p = parse_policy({"defaults": {"max_increase": .1, "min_rows": 90},
                          "overall": {"min_rows": 71},
                          "slices": [{"name": "West", "where": {"region": "west"},
                                      "max_increase": .05}]})
        self.assertEqual((p.scopes[0].limits.max_increase, p.scopes[0].limits.min_rows), (.1, 71))
        self.assertEqual((p.scopes[1].limits.max_increase, p.scopes[1].limits.min_rows), (.05, 90))

    def test_rejects_duplicate_names_and_equivalent_predicate_order(self):
        a = {"name": "a", "where": {"tier": "new", "region": "east"}}
        for b in ({"name": "a", "where": {"region": "west"}},
                  {"name": "b", "where": {"region": "east", "tier": "new"}}):
            with self.subTest(b=b), self.assertRaises(ValueError):
                parse_policy({"slices": [a, b]})

    def test_rejects_unknown_keys_bad_numbers_and_leaky_filters(self):
        for raw in ({"a": 1}, {"alpha": math.nan}, {"alpha": 10**600},
                    {"overall": {"min_rows": True}}, {"overall": {"max_increase": math.inf}},
                    {"slices": [{"name": "bad", "where": {"label": "1"}}]},
                    {"slices": [{"name": "bad", "where": {}}]}):
            with self.subTest(raw=str(raw)[:100]), self.assertRaises(ValueError):
                parse_policy(raw)

    def test_loader_rejects_duplicate_json_fields(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "policy.json"
            p.write_text('{"alpha":0.05,"alpha":0.5}')
            with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
                load(p)


class AnalysisTests(unittest.TestCase):
    @staticmethod
    def data(rows):
        return Dataset(("region", "device"), tuple(rows), "abc", "def")

    def test_brier_delta_is_paired_and_threshold_is_bounded(self):
        d = self.data([Pair(1, .7, .8, ("east", "mobile")),
                       Pair(0, .1, .4, ("west", "desktop"))])
        r = evaluate(d, parse_policy({}))["scopes"][0]
        self.assertAlmostEqual(r["baseline_brier"], .05)
        self.assertAlmostEqual(r["candidate_brier"], .10)
        self.assertAlmostEqual(r["delta_candidate_minus_baseline"], .05)
        self.assertEqual(r["interval"], {"lower": -1.0, "upper": 1.0})
        self.assertEqual(r["status"], "INCONCLUSIVE")

    def test_reference_hoeffding_radius_and_correction(self):
        single = math.sqrt(2 * math.log(2 / .05) / 1000)
        self.assertAlmostEqual(radius(1000, .05, 1), single)
        self.assertGreater(radius(1000, .05, 4), single)
        self.assertAlmostEqual(radius(4000, .05, 4), radius(1000, .05, 4) / 2)

    def test_upper_lower_interval_gates_and_insufficient_precedence(self):
        rows = [Pair(1, .5, .9, ("east", "mobile"))] * 250 + [
            Pair(0, .05, .98, ("west", "mobile"))] * 250 + [
            Pair(0, .9, .1, ("east", "desktop"))] * 250
        policy = parse_policy({"defaults": {"min_rows": 100, "min_negatives": 0, "min_positives": 0},
                               "slices": [{"name": "Negative-only west", "where": {"region": "west"}},
                                          {"name": "East", "where": {"region": "east"}},
                                          {"name": "Empty", "where": {"region": "north"}}]})
        r = evaluate(self.data(rows), policy)
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual([x["status"] for x in r["scopes"][1:]], ["FAIL", "PASS", "INCONCLUSIVE"])
        self.assertEqual(r["scopes"][-1]["interval"], None)
        self.assertEqual(r["method"]["family_size"], 4)
        self.assertAlmostEqual(r["method"]["per_scope_alpha"], .0125)

    def test_row_count_and_minority_class_are_independent_gates(self):
        rows = [Pair(0, .1, .95, ("east", "mobile"))] * 120
        policy = parse_policy({"defaults": {"min_rows": 100, "min_positives": 1}})
        r = evaluate(self.data(rows), policy)
        self.assertEqual(r["status"], "INCONCLUSIVE")
        self.assertIn("positives: 0 < 1", r["scopes"][0]["reason"])

    def test_overlapping_membership_counts_and_empty_union(self):
        rows = [Pair(0, .1, .2, ("east", "mobile")), Pair(1, .8, .7, ("west", "mobile"))]
        policy = parse_policy({"slices": [
            {"name": "East", "where": {"region": "east"}},
            {"name": "Mobile", "where": {"device": "mobile"}},
            {"name": "North", "where": {"region": "north"}},
            {"name": "South", "where": {"region": "south"}}]})
        r = evaluate(self.data(rows), policy)
        self.assertEqual(r["slice_overlap"][0], {"left": "East", "right": "Mobile",
                                                  "shared_rows": 1, "jaccard": .5})
        self.assertIsNone(r["slice_overlap"][-1]["jaccard"])

    def test_unknown_slice_column_is_input_error(self):
        policy = parse_policy({"slices": [{"name": "bad", "where": {"country": "US"}}]})
        with self.assertRaisesRegex(ValueError, "unknown metadata column"):
            evaluate(self.data([Pair(0, 0, 0, ("east", "mobile"))]), policy)

    def test_html_escapes_scope_names_and_predicates(self):
        policy = parse_policy({"slices": [{"name": '<script>alert(1)</script>',
                                          "where": {"region": "<img src=x>"}}]})
        result = evaluate(self.data([Pair(0, 0, 0, ("east", "mobile"))]), policy)
        html = render(result)
        self.assertNotIn("<script", html)
        self.assertNotIn("<img src=x>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("role=\"img\"", html)


class CLITests(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "slicegate", *map(str, args)],
                              capture_output=True, text=True)

    def test_seeded_demo_detects_planted_regression_and_replays(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            out, replay = path / "demo", path / "replay"
            run = self.cli("demo", "--output", out)
            self.assertEqual(run.returncode, 1, run.stderr)
            r = json.loads((out / "report.json").read_text())
            self.assertEqual(r["status"], "FAIL")
            self.assertEqual(r["scopes"][0]["status"], "PASS")
            self.assertLess(r["scopes"][0]["delta_candidate_minus_baseline"], 0)
            self.assertEqual(r["scopes"][3]["status"], "FAIL")
            self.assertGreater(r["scopes"][3]["interval"]["lower"], .02)
            self.assertNotIn("demo-000001", (out / "report.html").read_text())
            copy = self.cli("compare", "--baseline", out/"inputs/baseline.csv",
                            "--candidate", out/"inputs/candidate.csv", "--policy", out/"inputs/policy.json",
                            "--output", replay)
            self.assertEqual(copy.returncode, 1, copy.stderr)
            r.pop("demo")
            self.assertEqual(json.loads((replay / "report.json").read_text()), r)
            self.assertEqual((replay / "report.html").read_bytes(), (out / "report.html").read_bytes())

    def test_cli_pass_inconclusive_invalid_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            a, b, policy = p/"a.csv", p/"b.csv", p/"policy.json"
            csv_file(a, [(i, i % 2, 1 - i % 2, "east") for i in range(200)])
            csv_file(b, [(i, i % 2, i % 2, "east") for i in range(200)])
            policy.write_text("{}")
            def compare(dest):
                return self.cli("compare", "--baseline", a, "--candidate", b,
                                "--policy", policy, "--output", dest)
            self.assertEqual(compare(p/"pass").returncode, 0)
            policy.write_text('{"defaults":{"min_rows":500}}')
            self.assertEqual(compare(p/"uncertain").returncode, 3)
            policy.write_text("invalid-policy")
            self.assertEqual(compare(p/"invalid").returncode, 2)
            self.assertFalse((p/"invalid/report.json").exists())
            policy = p/"report.json"
            policy.write_text("{}")
            self.assertEqual(compare(p).returncode, 2)
            self.assertEqual(policy.read_text(), "{}")


if __name__ == "__main__":
    unittest.main()
