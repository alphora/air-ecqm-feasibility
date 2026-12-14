import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility.scoring import (  # noqa: E402
    SEVERITIES,
    band,
    band_range,
    calculate_scores,
    load_config,
    overall_score,
    score,
    severity_counts,
)
from helpers import SCORING_PATH  # noqa: E402


def findings(**counts):
    """findings(minor=2, moderate=1) -> list of C1 findings with ids 052-C1-01, 052-C1-02, ..."""
    return spread(C1=counts)


def spread(**per_criterion):
    """spread(C1=dict(minor=2), C3=dict(major=1)) -> findings in those criteria, with ids."""
    out = []
    for c, counts in per_criterion.items():
        n = 0
        for sev, count in counts.items():
            for _ in range(count):
                n += 1
                out.append({"id": f"052-{c}-{n:02d}", "severity": sev, "criterion": c})
    return out


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config(SCORING_PATH)

    def test_no_findings(self):
        self.assertEqual(score([], self.config), 100)

    def test_criterion_worked_examples(self):
        # ADR-0008 Worked Examples: the formula for one criterion's sub-score
        cases = [
            (dict(minor=2, moderate=1), 86, "High feasibility"),
            (dict(minor=3, moderate=2, major=1), 60, "Moderate feasibility"),
            (dict(severe=1, minor=2), 39, "Not feasible without significant change"),  # 64, capped at 39 (ADR-0013)
            (dict(severe=2, major=2), 10, "Not feasible without significant change"),
        ]
        for counts, expected, label in cases:
            with self.subTest(counts=counts):
                s = score(findings(**counts), self.config)
                self.assertEqual(s, expected)
                self.assertEqual(band(s, self.config), label)

    def test_floor_at_zero(self):
        self.assertEqual(score(findings(severe=5, major=5), self.config), 0)

    def test_single_severe_cap(self):
        self.assertEqual(score(findings(severe=1), self.config), 39)  # top of the 0–39 band

    def test_cap_does_not_raise_low_scores(self):
        # 3 severe = 90 deducted -> 10, below the cap; must stay 10.
        self.assertEqual(score(findings(severe=3), self.config), 10)

    def test_each_severity_deduction(self):
        for sev, ded in self.config["deductions"].items():
            with self.subTest(sev=sev):
                expected = 100 - ded
                if sev == "severe":
                    expected = min(expected, self.config["severeCap"])
                self.assertEqual(score(findings(**{sev: 1}), self.config), expected)

    def test_score_accepts_generator(self):
        gen = (f for f in findings(minor=1))
        self.assertEqual(score(gen, self.config), 97)

    def test_by_criterion(self):
        fs = spread(C1=dict(major=1), C2=dict(minor=2))
        result = calculate_scores(fs, self.config)
        self.assertEqual(result["byCriterion"], {"C1": 85, "C2": 94, "C3": 100, "C4": 100, "C5": 100})

    def test_by_criterion_severe_cap_is_per_criterion(self):
        result = calculate_scores(spread(C3=dict(severe=1)), self.config)
        self.assertEqual(result["byCriterion"]["C3"], 39)
        self.assertEqual(result["byCriterion"]["C1"], 100)

    def test_overall_worked_examples(self):
        # ADR-0013 Worked Examples: (findings, overall, band, classSetBy, workload, flags)
        cases = [
            ([], 100, "High feasibility", [], 0, []),
            (findings(minor=1), 100, "High feasibility", ["052-C1-01"], 3, []),  # 99.6
            (spread(C1=dict(minor=3), C2=dict(minor=3)), 98, "High feasibility", ["052-C1-01", "052-C1-02", "052-C1-03", "052-C2-01", "052-C2-02", "052-C2-03"], 18, []),  # 97.6
            (findings(moderate=1), 78, "Moderate feasibility", ["052-C1-01"], 8, []),  # 77.99
            (findings(major=1), 57, "Low feasibility", ["052-C1-01"], 15, []),  # 57.1
            (findings(severe=1), 31, "Not feasible without significant change", ["052-C1-01"], 30, []),  # 31.2
            (findings(severe=2), 23, "Not feasible without significant change", ["052-C1-01", "052-C1-02"], 60, []),  # 23.4
            # Measure 052 in the pilot: workload 105 (C1–C4), class set by 052-C3-01, flag 052-C5-02
            (
                spread(
                    C1=dict(minor=4, moderate=2),
                    C2=dict(trivial=1, minor=1, moderate=2),
                    C3=dict(major=1, moderate=4),
                    C4=dict(trivial=2, moderate=1),
                    C5=dict(moderate=1, major=1),
                ),
                46,  # 59 − 19 × 105/150 = 45.7 (C5's 23 points don't count)
                "Low feasibility",
                ["052-C3-01"],
                105,
                ["052-C5-02"],
            ),
        ]
        for fs, overall, label, set_by, load, flags in cases:
            with self.subTest(overall=overall, label=label):
                result = calculate_scores(fs, self.config)
                self.assertEqual(result["overall"], overall)
                self.assertEqual(result["band"], label)
                self.assertEqual(result["classSetBy"], set_by)
                self.assertEqual(result["workload"], load)
                self.assertEqual(result["flags"], flags)

    def test_adr_0014_worked_examples(self):
        # ADR-0014 Worked Examples: the two runs of measure 052 on 2026-12-14, before and
        # after its rules (a design decision makes terminology work moderate; direct
        # mappings are not findings). Both runs end at 69 and stay in the same class.
        first_run = dict(C3=dict(moderate=2, minor=1), C4=dict(moderate=1), C5=dict(major=1, moderate=2))
        second_run = dict(C3=dict(moderate=3, minor=1), C4=dict(moderate=1), C5=dict(major=1, minor=2))
        cases = [
            # 052-C1-01 minor -> moderate (pre/post-bronchodilator decision); 052-C2-01 dropped
            (
                spread(C1=dict(minor=4, moderate=3), C2=dict(minor=1, moderate=1), **first_run),
                spread(C1=dict(minor=3, moderate=4), C2=dict(moderate=1), **first_run),
                (74, 70),
                (76, 69),
            ),
            # Direct mappings 052-C2-02 and 052-C2-03 dropped
            (
                spread(C1=dict(moderate=4, minor=2), C2=dict(moderate=1, minor=2), **second_run),
                spread(C1=dict(moderate=4, minor=2), C2=dict(moderate=1), **second_run),
                (87, 68),
                (81, 69),
            ),
        ]
        for before, after, expected_before, expected_after in cases:
            with self.subTest(before=expected_before):
                b = calculate_scores(before, self.config)
                a = calculate_scores(after, self.config)
                self.assertEqual((b["workload"], b["overall"]), expected_before)
                self.assertEqual((a["workload"], a["overall"]), expected_after)
                self.assertEqual(a["band"], b["band"])

    def test_criterion_with_no_findings_scores_100(self):
        # ADR-0014: a direct mapping is not a finding, so C2 can have no findings at all.
        result = calculate_scores(spread(C1=dict(moderate=1), C3=dict(minor=1)), self.config)
        self.assertEqual(result["byCriterion"]["C2"], 100)
        self.assertEqual(result["workload"], 11)
        self.assertEqual(result["overall"], 78)  # 79 − 19 × 11/150 = 77.6
        self.assertEqual(result["classSetBy"], ["052-C1-01"])

    def test_c5_never_changes_the_score(self):
        base = calculate_scores(findings(moderate=1), self.config)
        for c5 in (dict(trivial=3), dict(minor=2), dict(moderate=4), dict(major=2), dict(severe=1)):
            with self.subTest(c5=c5):
                result = calculate_scores(spread(C1=dict(moderate=1), C5=c5), self.config)
                self.assertEqual(result["overall"], base["overall"])
                self.assertEqual(result["band"], base["band"])
                self.assertEqual(result["workload"], base["workload"])

    def test_c5_major_is_a_flag(self):
        result = calculate_scores(spread(C5=dict(major=1, moderate=1)), self.config)
        self.assertEqual((result["overall"], result["band"]), (100, "High feasibility"))
        self.assertEqual(result["flags"], ["052-C5-01"])  # the moderate one isn't a flag
        self.assertEqual(result["blockedBy"], [])

    def test_c5_severe_blocks(self):
        result = calculate_scores(spread(C1=dict(minor=1), C5=dict(severe=1, major=1)), self.config)
        self.assertEqual(result["blockedBy"], ["052-C5-01"])
        self.assertEqual(result["flags"], ["052-C5-02"])  # severe blocks, major still flags
        self.assertEqual(result["band"], "High feasibility")  # technical effort is unchanged

    def test_technical_severe_does_not_block(self):
        result = calculate_scores(findings(severe=1), self.config)
        self.assertEqual(result["blockedBy"], [])
        self.assertEqual(result["band"], "Not feasible without significant change")

    def test_class_never_leaks(self):
        # However much work, a measure stays inside its class; one more severity level always moves it down.
        for sev, (low, high) in (("minor", (80, 100)), ("moderate", (60, 79)), ("major", (40, 59)), ("severe", (0, 39))):
            for n in (1, 5, 50):
                with self.subTest(sev=sev, n=n):
                    s = calculate_scores(findings(**{sev: n}), self.config)["overall"]
                    self.assertTrue(low <= s <= high, s)
                    self.assertEqual(band(s, self.config), calculate_scores(findings(**{sev: n}), self.config)["band"])

    def test_workload_saturates_at_class_floor(self):
        self.assertEqual(overall_score(findings(major=10), self.config)[0], 40)  # workload 150
        self.assertEqual(overall_score(findings(major=30), self.config)[0], 40)

    def test_more_work_ranks_lower_within_class(self):
        a = calculate_scores(spread(C3=dict(major=1)), self.config)["overall"]
        b = calculate_scores(spread(C3=dict(major=1), C1=dict(moderate=3)), self.config)["overall"]
        self.assertEqual(a, 57)
        self.assertLess(b, a)

    def test_overall_rounds_half_up(self):
        config = dict(self.config, workloadScale=38)
        # 59 − 19 × 21/38 = 48.5 → 49 (Python's round() would give 48)
        self.assertEqual(overall_score(spread(C1=dict(major=1, minor=2)), config)[0], 49)

    def test_band_range(self):
        cases = {
            "High feasibility": (80, 100),
            "Moderate feasibility": (60, 79),
            "Low feasibility": (40, 59),
            "Not feasible without significant change": (0, 39),
        }
        for label, expected in cases.items():
            with self.subTest(label=label):
                self.assertEqual(band_range(label, self.config), expected)

    def test_calculate_scores_accepts_generator(self):
        gen = (f for f in spread(C2=dict(severe=1)))
        result = calculate_scores(gen, self.config)
        self.assertEqual(result["byCriterion"]["C2"], 39)
        self.assertEqual(result["workload"], 30)

    def test_calculate_scores_empty(self):
        result = calculate_scores([], self.config)
        self.assertEqual(result["overall"], 100)
        self.assertEqual(set(result["byCriterion"]), set(self.config["criteria"]))

    def test_band_boundaries(self):
        cases = [
            (100, "High feasibility"),
            (80, "High feasibility"),
            (79, "Moderate feasibility"),
            (60, "Moderate feasibility"),
            (59, "Low feasibility"),
            (40, "Low feasibility"),
            (39, "Not feasible without significant change"),
            (0, "Not feasible without significant change"),
        ]
        for value, label in cases:
            with self.subTest(value=value):
                self.assertEqual(band(value, self.config), label)

    def test_band_no_match_raises(self):
        with self.assertRaises(ValueError):
            band(-1, self.config)

    def test_severity_counts(self):
        counts = severity_counts(findings(minor=2, severe=1))
        self.assertEqual(list(counts), list(SEVERITIES))
        self.assertEqual(counts["minor"], 2)
        self.assertEqual(counts["severe"], 1)
        self.assertEqual(counts["trivial"], 0)

    def test_severity_counts_empty(self):
        self.assertEqual(severity_counts([]), {s: 0 for s in SEVERITIES})


class LoadConfigTests(unittest.TestCase):
    def _write(self, tmp, config):
        path = Path(tmp) / "scoring.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        return path

    def _valid(self):
        return json.loads(SCORING_PATH.read_text(encoding="utf-8"))

    def test_real_config_loads(self):
        config = load_config(SCORING_PATH)
        self.assertEqual(config["maxScore"], 100)

    def test_missing_severity(self):
        config = self._valid()
        del config["deductions"]["major"]
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError) as cm:
                load_config(self._write(tmp, config))
        self.assertIn("major", str(cm.exception))

    def test_missing_deductions_entirely(self):
        config = self._valid()
        del config["deductions"]
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                load_config(self._write(tmp, config))

    def test_missing_required_keys(self):
        for key in (
            "maxScore", "severeCap", "bands", "criteria", "classBySeverity", "scoredCriteria", "workloadScale", "flags", "blocking"
        ):
            with self.subTest(key=key):
                config = self._valid()
                del config[key]
                with tempfile.TemporaryDirectory() as tmp:
                    with self.assertRaises(ValueError) as cm:
                        load_config(self._write(tmp, config))
                self.assertIn(key, str(cm.exception))

    def test_class_by_severity_must_cover_every_severity(self):
        config = self._valid()
        del config["classBySeverity"]["none"]
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError) as cm:
                load_config(self._write(tmp, config))
        self.assertIn("none", str(cm.exception))

    def test_class_by_severity_must_name_real_bands(self):
        config = self._valid()
        config["classBySeverity"]["major"] = "Bogus band"
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError) as cm:
                load_config(self._write(tmp, config))
        self.assertIn("Bogus band", str(cm.exception))

    def test_workload_scale_must_be_positive(self):
        config = self._valid()
        config["workloadScale"] = 0
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                load_config(self._write(tmp, config))


if __name__ == "__main__":
    unittest.main()
