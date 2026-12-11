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
    calculate_scores,
    load_config,
    overall_score,
    score,
    severity_counts,
)
from helpers import SCORING_PATH  # noqa: E402


def findings(**counts):
    """findings(minor=2, moderate=1) -> list of findings (criterion C1 unless given)."""
    out = []
    for sev, n in counts.items():
        out += [{"severity": sev, "criterion": "C1"} for _ in range(n)]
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
            (dict(severe=1, minor=2), 40, "Low feasibility"),  # 64, capped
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
        self.assertEqual(score(findings(severe=1), self.config), 40)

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
        fs = [
            {"severity": "major", "criterion": "C1"},
            {"severity": "minor", "criterion": "C2"},
            {"severity": "minor", "criterion": "C2"},
        ]
        result = calculate_scores(fs, self.config)
        self.assertEqual(result["byCriterion"], {"C1": 85, "C2": 94, "C3": 100, "C4": 100, "C5": 100})
        self.assertEqual(result["overall"], 96)  # (85 + 94 + 300) / 5 = 95.8
        self.assertEqual(result["band"], "High feasibility")

    def test_by_criterion_severe_cap_is_per_criterion(self):
        fs = [{"severity": "severe", "criterion": "C3"}]
        result = calculate_scores(fs, self.config)
        self.assertEqual(result["byCriterion"]["C3"], 40)
        self.assertEqual(result["byCriterion"]["C1"], 100)
        self.assertEqual(result["overall"], 40)

    def test_overall_worked_examples(self):
        # ADR-0012 Worked Examples
        def spread(**per_criterion):
            """spread(C1=dict(minor=2), C3=dict(major=1)) -> findings in those criteria."""
            return [
                {"severity": sev, "criterion": c}
                for c, counts in per_criterion.items()
                for sev, n in counts.items()
                for _ in range(n)
            ]

        cases = [
            # Measure 052 in the pilot: sub-scores 72, 80, 53, 90, 77
            (
                spread(
                    C1=dict(minor=4, moderate=2),
                    C2=dict(trivial=1, minor=1, moderate=2),
                    C3=dict(moderate=4, major=1),
                    C4=dict(trivial=2, moderate=1),
                    C5=dict(moderate=1, major=1),
                ),
                {"C1": 72, "C2": 80, "C3": 53, "C4": 90, "C5": 77},
                74,
                "Moderate feasibility",
            ),
            # Everything in one criterion: that criterion floors at 0, the rest are 100
            (spread(C3=dict(major=7)), {"C1": 100, "C2": 100, "C3": 0, "C4": 100, "C5": 100}, 80, "High feasibility"),
            # One severe anywhere caps the overall score
            (spread(C1=dict(minor=2), C3=dict(severe=1)), {"C1": 94, "C2": 100, "C3": 40, "C4": 100, "C5": 100}, 40, "Low feasibility"),
            # Problems everywhere
            (
                spread(**{c: dict(major=4) for c in ("C1", "C2", "C3", "C4", "C5")}),
                {"C1": 40, "C2": 40, "C3": 40, "C4": 40, "C5": 40},
                40,
                "Low feasibility",
            ),
        ]
        for fs, by_criterion, expected, label in cases:
            with self.subTest(expected=expected, by_criterion=by_criterion):
                result = calculate_scores(fs, self.config)
                self.assertEqual(result["byCriterion"], by_criterion)
                self.assertEqual(result["overall"], expected)
                self.assertEqual(result["band"], label)

    def test_overall_does_not_fall_to_zero_from_many_findings(self):
        # Under the ADR-0008 formula these 20 findings (128 points) scored 0.
        fs = [{"severity": "moderate", "criterion": c} for c in ("C1", "C2", "C3", "C4", "C5") for _ in range(3)]
        self.assertEqual(calculate_scores(fs, self.config)["overall"], 76)

    def test_overall_rounds_half_up(self):
        self.assertEqual(overall_score({"C1": 70, "C2": 71}, [], self.config), 71)  # 70.5
        self.assertEqual(overall_score({"C1": 70, "C2": 70, "C3": 71}, [], self.config), 70)  # 70.33
        self.assertEqual(overall_score({"C1": 70, "C2": 71, "C3": 71}, [], self.config), 71)  # 70.67

    def test_overall_severe_cap_does_not_raise(self):
        fs = [{"severity": "severe", "criterion": "C1"}]
        self.assertEqual(overall_score({"C1": 10, "C2": 20}, fs, self.config), 15)
        self.assertEqual(overall_score({"C1": 90, "C2": 100}, fs, self.config), 40)

    def test_calculate_scores_accepts_generator(self):
        gen = ({"severity": "severe", "criterion": "C2"} for _ in range(1))
        result = calculate_scores(gen, self.config)
        self.assertEqual(result["byCriterion"]["C2"], 40)
        self.assertEqual(result["overall"], 40)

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
        for key in ("maxScore", "severeCap", "bands", "criteria"):
            with self.subTest(key=key):
                config = self._valid()
                del config[key]
                with tempfile.TemporaryDirectory() as tmp:
                    with self.assertRaises(ValueError) as cm:
                        load_config(self._write(tmp, config))
                self.assertIn(key, str(cm.exception))


if __name__ == "__main__":
    unittest.main()
