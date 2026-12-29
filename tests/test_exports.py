import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from xml.etree import ElementTree as ET

from resultreview.cli import main

FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "classifier"


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.report = self.root / "review.html"

    def run_case(self, case, *args):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(["compare", str(FIXTURE / "baseline"), str(FIXTURE / case),
                         "--policy", str(FIXTURE / "review.toml"), "--output", str(self.report), *map(str, args)])

    def test_dashboard_and_csv_agree_with_json_on_all_verdicts(self):
        sheet = self.root / "tables" / "out.csv"
        dashboard = self.root / "ci" / "out.xml"
        for code, case in enumerate(("reordered", "candidate", "different-data")):
            with self.subTest(case=case):
                self.assertEqual(self.run_case(case, "--csv", sheet, "--junit", dashboard), code)
                result = json.loads(self.report.with_suffix(".json").read_bytes())
                with sheet.open(encoding="utf-8", newline="") as stream:
                    rows = list(csv.DictReader(stream))
                self.assertEqual({row["verdict"] for row in rows}, {result["status"]})
                self.assertEqual(len(rows), len(result["findings"]) + len(result["errors"]))
                suite = ET.parse(dashboard).getroot()
                self.assertEqual(int(suite.get("tests")), len(rows))
                self.assertEqual(bool(int(suite.get("failures"))), code == 1)
                self.assertEqual(bool(int(suite.get("errors"))), code == 2)

    def test_collisions_rejected_before_writing_any_output(self):
        sheet = self.root / "out.csv"
        for args in [("--csv", sheet, "--summary", sheet), ("--csv", self.report / "out.csv"),
                     ("--junit", sheet), ("--csv", FIXTURE / "baseline" / "bad.csv")]:
            with self.subTest(args=args):
                self.assertEqual(self.run_case("reordered", *args), 2)
                self.assertFalse(self.report.exists())
                self.assertFalse(sheet.exists())
