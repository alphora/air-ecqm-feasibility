import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import measure_info as mi  # noqa: E402

GROUP = ["", "Measure Number", "", "Measure Details"] + [""] * 8
NAMES = ["Measure Title", "CMS eCQM ID", "eCQM\nCBE", "CBE", "Quality Number (Q#)",
         "Measure Description", "Core Measure", "Measure Type", "High Priority",
         "Appropriate Use", "Primary Measure Steward", "Medicare Part B Claims", "CSV",
         "eCQM", "Medicare CQM", "Medicare eCQM", "Administrative Claims", "MIPS CQM",
         "Substantive changes to measures-2027", "New measures-2027"]


def row(title, q, ecqm="N/A", cbe="N/A", hp="-", sub="", new="", core="X", ecqm_flag="-"):
    return [title, ecqm, "N/A", cbe, q, "desc", core, "Process", hp, "-", "Steward Inc",
            "-", "-", ecqm_flag, "-", "-", "-", "X", sub, new]


def write_csv(d: Path, name="MIPS 2027 List.csv", rows=None):
    p = d / name
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(GROUP)
        w.writerow(NAMES)
        for r in rows or []:
            w.writerow(r)
    return p


class MeasureInfoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.csv = write_csv(self.dir, rows=[
            row("Diabetes A1c", "001", ecqm="CMS122v15", cbe="0059", hp="!\n(Outcome)",
                sub="X", ecqm_flag="X"),
            row("COPD Spirometry", "052", cbe="0102"),
            row("Weird Priority", "398", hp="Outcome\nX", new="X"),
            [],  # blank spacer row
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def test_header_parsing_and_lookup(self):
        info = mi.lookup(self.csv, "052")
        self.assertEqual(info["title"], "COPD Spirometry")
        self.assertEqual(info["cbe"], "0102")
        self.assertEqual(info["steward"], "Steward Inc")

    def test_quality_number_leading_zeros_equivalent(self):
        self.assertEqual(mi.lookup(self.csv, "1")["title"], "Diabetes A1c")
        self.assertEqual(mi.lookup(self.csv, "001")["title"], "Diabetes A1c")

    def test_normalization(self):
        d = mi.lookup(self.csv, "001")
        self.assertEqual(d["cmsEcqmId"], "CMS122v15")
        self.assertTrue(d["highPriority"])
        self.assertEqual(d["highPriorityType"], "Outcome")
        self.assertIs(d["collectionTypes"]["ecqm"], True)
        self.assertIs(d["collectionTypes"]["csv"], False)
        self.assertIs(d["substantiveChanges2027"], True)
        self.assertIs(d["new2027"], False)
        self.assertEqual(d["raw"]["High Priority"], "!\n(Outcome)")
        n = mi.lookup(self.csv, "052")
        self.assertIsNone(n["cmsEcqmId"])
        self.assertIsNone(n["ecqmCbe"])
        self.assertIs(n["highPriority"], False)
        self.assertEqual(n["raw"]["CMS eCQM ID"], "N/A")
        self.assertIs(mi.lookup(self.csv, "398")["new2027"], True)

    def test_flag_helpers(self):
        self.assertIs(mi.to_flag("X"), True)
        self.assertIs(mi.to_flag("-"), False)
        self.assertIsNone(mi.to_flag("N/A"))
        self.assertIsNone(mi.to_flag(""))
        self.assertEqual(mi.high_priority("Outcome\nX"), (True, "Outcome"))
        self.assertEqual(mi.high_priority("!\n(Care Coordination)"), (True, "Care Coordination"))
        self.assertEqual(mi.high_priority("-"), (False, None))

    def test_program_year(self):
        self.assertEqual(mi.program_year("MIPS 2027 Clinical Quality Measures.csv"), 2027)
        self.assertEqual(mi.program_year("list_2026.csv"), 2026)
        self.assertIsNone(mi.program_year("list.csv"))
        self.assertEqual(mi.lookup(self.csv, "052")["programYear"], 2027)

    def test_not_found(self):
        self.assertIsNone(mi.lookup(self.csv, "999"))

    def test_find_csv(self):
        self.assertEqual(mi.find_csv(self.dir), self.csv)
        write_csv(self.dir, name="other.csv")
        with self.assertRaises(ValueError):
            mi.find_csv(self.dir)
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaises(FileNotFoundError):
                mi.find_csv(Path(empty))

    def test_main_exit_codes(self):
        orig = mi.LIST_DIR
        mi.LIST_DIR = self.dir
        try:
            import contextlib
            import io
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(mi.main(["052"]), 0)
                self.assertEqual(json.loads(out.getvalue())["qualityNumber"], "052")
                self.assertEqual(mi.main(["999"]), 1)
            self.assertIn("not found", err.getvalue())
        finally:
            mi.LIST_DIR = orig

    def test_program_year_path_styles(self):
        # | platform        | path                                   | file name used |
        # | macOS/Linux     | /in/measure-list/MIPS 2027 list.csv    | MIPS 2027 list.csv |
        # | Windows \       | C:\in\measure-list\MIPS 2027 list.csv  | MIPS 2027 list.csv |
        # | Windows /       | C:/in/measure-list/MIPS 2027 list.csv  | MIPS 2027 list.csv |
        for p in (PurePosixPath("/in/measure-list/MIPS 2027 list.csv"),
                  PureWindowsPath(r"C:\in\measure-list\MIPS 2027 list.csv"),
                  PureWindowsPath("C:/in/measure-list/MIPS 2027 list.csv")):
            self.assertEqual(mi.program_year(p.name), 2027)
        # program_year also copes with a full path string in either separator style
        self.assertEqual(mi.program_year(r"C:\in\MIPS 2027 list.csv"), 2027)
        self.assertEqual(mi.program_year("C:/in/MIPS 2027 list.csv"), 2027)
        self.assertEqual(mi.program_year("/in/2026 dir/MIPS 2027 list.csv"), 2027)


if __name__ == "__main__":
    unittest.main()
