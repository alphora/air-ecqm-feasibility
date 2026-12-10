import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import parse_spec  # noqa: E402

SPEC = """\
<!-- source: 2026_Measure_999_MIPSCQM.pdf; engine: pypdf 7.3.1 -->
<!-- image-only pages: 3 -->

<!-- page: 1 -->

Performance Met: Good (G9001)
OR
Performance Not Met: Bad (G9002)

<!-- page: 2 -->

Denominator Exception: Reason (G9003 and G9004)

<!-- page: 3 -->
"""


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = parse_spec.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class TempSpecCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "2026_Measure_999_MIPSCQM.md"
        self.path.write_text(SPEC, encoding="utf-8")


class ResolveTests(TempSpecCase):
    def test_measure_number(self):
        self.assertEqual(parse_spec.resolve_spec("999", self.dir), self.path)

    def test_measure_number_uses_module_default_folder(self):
        with mock.patch.object(parse_spec, "SPECS_MD_DIR", self.dir):
            self.assertEqual(parse_spec.resolve_spec("999"), self.path)

    def test_unknown_measure(self):
        with self.assertRaisesRegex(FileNotFoundError, "convert_specs"):
            parse_spec.resolve_spec("123", self.dir)

    def test_path(self):
        self.assertEqual(parse_spec.resolve_spec(str(self.path)), self.path)

    def test_missing_path(self):
        with self.assertRaises(FileNotFoundError):
            parse_spec.resolve_spec(str(self.dir / "nope.md"))

    def test_three_digit_folder_name_is_not_a_measure_number_when_path_given(self):
        sub = self.dir / "123"
        sub.mkdir()
        (sub / "spec.md").write_text(SPEC, encoding="utf-8")
        self.assertEqual(parse_spec.resolve_spec(str(sub / "spec.md")), sub / "spec.md")

    def test_measure_pattern(self):
        # measure  pattern                  matches
        # 052      *_Measure_052_*.md       2026_Measure_052_MIPSCQM.md (any OS; no path separators)
        pattern = parse_spec.measure_pattern("052")
        self.assertEqual(pattern, "*_Measure_052_*.md")
        self.assertNotIn("/", pattern)
        self.assertNotIn("\\", pattern)


class CliTests(TempSpecCase):
    def test_text_output(self):
        code, out, _ = run(str(self.path))
        self.assertEqual(code, 0)
        self.assertIn("image-only pages: 3", out)
        self.assertIn("performance-met: G9001", out)
        self.assertIn("performance-not-met: G9002", out)
        self.assertIn("denominator-exception: G9003, G9004  FLAGGED", out)
        self.assertIn("flags (1):", out)
        self.assertIn("p2 block-code-count", out)

    def test_clean_spec_reports_none(self):
        clean = self.dir / "clean.md"
        clean.write_text(SPEC.replace(" and G9004", ""), encoding="utf-8")
        _, out, _ = run(str(clean))
        self.assertIn("flags (0):\n  none", out)

    def test_long_code_lists_are_shortened(self):
        long = self.dir / "long.md"
        codes = ", ".join(f"J{n}" for n in range(10, 40))
        long.write_text(f"<!-- page: 1 -->\nDENOMINATOR EXCLUSIONS: {codes}\n", encoding="utf-8")
        _, out, _ = run(str(long))
        self.assertIn("(30 codes)", out)

    def test_json_output(self):
        code, out, _ = run(str(self.path), "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["file"], self.path.name)
        self.assertEqual(data["imageOnlyPages"], [3])
        self.assertEqual([b["label"] for b in data["blocks"]],
                         ["performance-met", "performance-not-met", "denominator-exception"])
        self.assertEqual([b["flagged"] for b in data["blocks"]], [False, False, True])
        self.assertEqual(data["flags"][0]["kind"], "block-code-count")

    def test_missing_file_exit_2(self):
        code, _, err = run(str(self.dir / "nope.md"))
        self.assertEqual(code, 2)
        self.assertIn("not a file", err)

    def test_measure_number_argument(self):
        with mock.patch.object(parse_spec, "SPECS_MD_DIR", self.dir):
            code, out, _ = run("999")
        self.assertEqual(code, 0)
        self.assertIn("2026_Measure_999_MIPSCQM.md", out)


if __name__ == "__main__":
    unittest.main()
