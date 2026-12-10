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

    def test_worked_examples(self):
        # ADR-0008 Worked Examples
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
        self.assertEqual(result["overall"], 100 - 15 - 6)
        self.assertEqual(result["band"], "Moderate feasibility")  # 79

    def test_by_criterion_severe_cap_is_per_criterion(self):
        fs = [{"severity": "severe", "criterion": "C3"}]
        result = calculate_scores(fs, self.config)
        self.assertEqual(result["byCriterion"]["C3"], 40)
        self.assertEqual(result["byCriterion"]["C1"], 100)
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
