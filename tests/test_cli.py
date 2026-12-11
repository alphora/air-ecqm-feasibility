import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import score  # noqa: E402
from feasibility.render import SUMMARY_COLUMNS  # noqa: E402
from helpers import make_finding, make_report  # noqa: E402


def write(directory: Path, name: str, data) -> Path:
    path = directory / name
    path.write_text(data if isinstance(data, str) else json.dumps(data, indent=2), encoding="utf-8")
    return path


FILED = "052-test-measure"  # folder for the helper report ("Test Measure")


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = score.main(argv)
    return code, out.getvalue(), err.getvalue()


def read_summary(directory: Path):
    with open(directory / "summary.csv", encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


class CliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_single_valid_report(self):
        write(self.dir, "052.json", make_report(findings=[make_finding("052-C1-01", "moderate")]))
        code, out, _ = run([str(self.dir)])
        self.assertEqual(code, 0)
        data = json.loads((self.dir / FILED / "052.json").read_text(encoding="utf-8"))
        self.assertEqual(data["scores"]["overall"], 78)  # moderate class: 79 − 19 × 8/150
        self.assertEqual(data["scores"]["byCriterion"]["C1"], 92)
        self.assertTrue((self.dir / FILED / "052.md").is_file())
        self.assertIn("# Measure 052", (self.dir / FILED / "052.md").read_text(encoding="utf-8"))
        rows = read_summary(self.dir)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], SUMMARY_COLUMNS)
        self.assertEqual(rows[1][0], "052")
        self.assertIn("Scored 1 report(s); 0 invalid", out)
        self.assertNotIn(b"\r\n", (self.dir / "summary.csv").read_bytes())  # LF on every OS
        summary_md = (self.dir / "summary.md").read_text(encoding="utf-8")
        self.assertIn("# Feasibility Summary", summary_md)
        self.assertIn("| [052](052-test-measure/052.md) |", summary_md)
        self.assertFalse((self.dir / "summary.json").exists())

    def test_ai_supplied_scores_overwritten(self):
        report = make_report(findings=[make_finding("052-C1-01", "minor")])
        report["scores"] = {"overall": 5, "band": "Bogus", "byCriterion": {"C1": 1}}
        write(self.dir, "052.json", report)
        self.assertEqual(run([str(self.dir)])[0], 0)
        data = json.loads((self.dir / FILED / "052.json").read_text(encoding="utf-8"))
        self.assertEqual(data["scores"]["overall"], 100)  # high class: 100 − 20 × 3/150 = 99.6
        self.assertEqual(data["scores"]["band"], "High feasibility")
        self.assertEqual(data["scores"]["byCriterion"]["C1"], 97)
        self.assertEqual(data["scores"]["byCriterion"]["C2"], 100)

    def test_no_specification_report_scores_removed(self):
        report = make_report(
            status="no-specification",
            source={"specFile": None, "specYear": None, "targetProgramYear": 2027},
            scores={"overall": 50},
        )
        write(self.dir, "052.json", report)
        self.assertEqual(run([str(self.dir)])[0], 0)
        data = json.loads((self.dir / FILED / "052.json").read_text(encoding="utf-8"))
        self.assertNotIn("scores", data)
        md = (self.dir / FILED / "052.md").read_text(encoding="utf-8")
        self.assertIn("## Status", md)

    def test_invalid_report_left_unchanged_and_sibling_scored(self):
        bad = make_report(findings=[make_finding("052-C1-01", "critical")])
        bad_text = json.dumps(bad, indent=2)
        write(self.dir, "052.json", bad_text)
        write(self.dir, "053.json", make_report(measure={"number": "053", "title": "Good"}))
        code, _, err = run([str(self.dir)])
        self.assertEqual(code, 1)
        self.assertEqual((self.dir / "052.json").read_text(encoding="utf-8"), bad_text)
        self.assertFalse((self.dir / "052.md").exists())
        self.assertIn("INVALID 052.json", err)
        self.assertIn("$.findings[0].severity", err)
        good = json.loads((self.dir / "053-good" / "053.json").read_text(encoding="utf-8"))
        self.assertIn("scores", good)
        self.assertTrue((self.dir / "053-good" / "053.md").exists())
        self.assertFalse((self.dir / "053.json").exists())
        rows = read_summary(self.dir)
        self.assertEqual([r[0] for r in rows[1:]], ["053"])

    def test_filename_measure_mismatch_is_invalid(self):
        write(self.dir, "099.json", make_report())
        code, _, err = run([str(self.dir)])
        self.assertEqual(code, 1)
        self.assertIn("does not match measure number", err)

    def test_malformed_json(self):
        write(self.dir, "052.json", "{ not json")
        code, _, err = run([str(self.dir)])
        self.assertEqual(code, 1)
        self.assertIn("not valid JSON", err)
        self.assertEqual((self.dir / "052.json").read_text(encoding="utf-8"), "{ not json")
        self.assertEqual(len(read_summary(self.dir)), 1)  # header only

    def test_json_array_top_level(self):
        write(self.dir, "052.json", "[]")
        self.assertEqual(run([str(self.dir)])[0], 1)

    def test_nonexistent_dir(self):
        code, _, err = run([str(self.dir / "missing")])
        self.assertEqual(code, 2)
        self.assertIn("not found", err)

    def test_multiple_reports_sorted_by_measure(self):
        for n in ("300", "007", "052"):
            write(self.dir, f"{n}.json", make_report(measure={"number": n, "title": f"M{n}"}))
        self.assertEqual(run([str(self.dir)])[0], 0)
        rows = read_summary(self.dir)
        self.assertEqual([r[0] for r in rows[1:]], ["007", "052", "300"])

    def test_empty_dir(self):
        code, out, _ = run([str(self.dir)])
        self.assertEqual(code, 0)
        self.assertEqual(read_summary(self.dir), [SUMMARY_COLUMNS])

    def test_idempotent(self):
        write(self.dir, "052.json", make_report(findings=[make_finding()]))
        run([str(self.dir)])
        first = (self.dir / FILED / "052.json").read_text(encoding="utf-8")
        md1 = (self.dir / FILED / "052.md").read_text(encoding="utf-8")
        self.assertEqual(run([str(self.dir)])[0], 0)
        self.assertEqual((self.dir / FILED / "052.json").read_text(encoding="utf-8"), first)
        self.assertEqual((self.dir / FILED / "052.md").read_text(encoding="utf-8"), md1)

    def test_new_report_is_filed_into_its_folder(self):
        write(self.dir, "052.json", make_report(measure={"number": "052", "title": "T", "shortName": "COPD Spirometry"}))
        self.assertEqual(run([str(self.dir)])[0], 0)
        self.assertFalse((self.dir / "052.json").exists())
        self.assertTrue((self.dir / "052-copd-spirometry" / "052.json").is_file())
        self.assertTrue((self.dir / "052-copd-spirometry" / "052.md").is_file())

    def test_stale_top_level_markdown_removed(self):
        write(self.dir, "052.json", make_report())
        (self.dir / "052.md").write_text("old", encoding="utf-8")
        run([str(self.dir)])
        self.assertFalse((self.dir / "052.md").exists())

    def test_folder_renamed_when_short_name_changes(self):
        write(self.dir, "052.json", make_report())
        run([str(self.dir)])
        path = self.dir / FILED / "052.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["measure"]["shortName"] = "New Name"
        path.write_text(json.dumps(report), encoding="utf-8")
        self.assertEqual(run([str(self.dir)])[0], 0)
        self.assertFalse((self.dir / FILED).exists())  # empty old folder removed
        self.assertTrue((self.dir / "052-new-name" / "052.json").is_file())
        self.assertTrue((self.dir / "052-new-name" / "052.md").is_file())

    def test_duplicate_reports_for_one_measure_are_invalid(self):
        write(self.dir, "052.json", make_report())
        (self.dir / "052-other").mkdir()
        write(self.dir / "052-other", "052.json", make_report())
        code, _, err = run([str(self.dir)])
        self.assertEqual(code, 1)
        self.assertIn("more than one report for measure 052", err)
        self.assertTrue((self.dir / "052.json").exists())  # nothing moved

    def test_work_folder_and_other_files_ignored(self):
        (self.dir / "work").mkdir()
        write(self.dir / "work", "052-extract.json", {"x": 1})
        write(self.dir, "notes.json", {"x": 1})
        code, out, _ = run([str(self.dir)])
        self.assertEqual(code, 0)
        self.assertIn("Scored 0 report(s)", out)

    def test_summary_links_to_measure_reports(self):
        write(self.dir, "052.json", make_report(findings=[make_finding()]))
        run([str(self.dir)])
        summary = (self.dir / "summary.md").read_text(encoding="utf-8")
        self.assertIn(f"| [052]({FILED}/052.md) |", summary)
        md = (self.dir / FILED / "052.md").read_text(encoding="utf-8")
        self.assertIn("[Back to the summary](../summary.md)", md)


if __name__ == "__main__":
    unittest.main()
