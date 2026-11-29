from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from resultreview.compare import Comparison
from resultreview.report import render

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "examples" / "classifier"


class DeliveryTests(unittest.TestCase):
    def test_each_exit_code_still_writes_a_report(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for candidate, verdict, exit_code in (
                ("candidate", "regression", 1),
                ("reordered", "passed", 0),
                ("different-data", "incomparable", 2),
            ):
                with self.subTest(candidate=candidate):
                    report = root / (candidate + ".html")
                    summary = root / (candidate + ".md")
                    run = subprocess.run(
                        [
                            sys.executable, "-X", "utf8", "-m", "resultreview", "compare",
                            str(FIXTURES / "baseline"), str(FIXTURES / candidate),
                            "--policy", str(FIXTURES / "review.toml"), "--output", str(report),
                            "--summary", str(summary),
                        ],
                        capture_output=True, text=True, encoding="utf-8", timeout=30,
                    )
                    self.assertEqual(run.returncode, exit_code, run.stdout + run.stderr)
                    data = json.loads(report.with_suffix(".json").read_text(encoding="utf-8"))
                    self.assertEqual((data["status"], data["exit_code"]), (verdict, exit_code))
                    doc = report.read_text(encoding="utf-8")
                    self.assertIn("ResultReview", doc)
                    self.assertIn(report.with_suffix(".json").name, doc)
                    if exit_code == 1:
                        self.assertIn("data:image/png;base64,", doc)
                        self.assertIn("13.0 pp", doc)
                        self.assertIn("3.0 pp max drop", summary.read_text(encoding="utf-8"))
                    if exit_code == 2:
                        self.assertIn("What prevented comparison", doc)
                        self.assertNotIn("<table>", doc)

    def test_report_escapes_user_supplied_text(self) -> None:
        unsafe = Comparison(
            name="<April & notes>",
            errors=['Run "A" used <other> & "B".'],
        )
        result = render(unsafe)
        self.assertIn("&lt;April &amp; notes&gt;", result)
        self.assertIn("&lt;other&gt;", result)
        self.assertNotIn("<other>", result)
        self.assertNotIn("<April", result)


if __name__ == "__main__":
    unittest.main()
