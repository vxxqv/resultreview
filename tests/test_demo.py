from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from resultreview.compare import compare_paths


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def build_demo(output: Path, *arguments: str) -> None:
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_demo.py"), "--output", str(output), *arguments],
        check=True,
        capture_output=True,
        timeout=30,
        env={**os.environ, "VERCEL_ENV": "preview"},
    )


class DemoTests(unittest.TestCase):
    def test_offline_demo_links_and_download_cover_all_comparisons(self) -> None:
        pages = {"index.html": 1, "reordered.html": 0, "incomparable.html": 2, "coverage.html": 2}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            build_demo(output)
            for filename, expected in pages.items():
                with self.subTest(page=filename):
                    page = output / filename
                    doc = page.read_text(encoding="utf-8")
                    self.assertIn(f'<a href="{filename}" aria-current="page">', doc)
                    for target in pages:
                        self.assertIn(f'<a href="{target}"', doc)
                    self.assertIn('href="classifier-fixtures.zip"', doc)
                    self.assertNotIn("https://static.cloudflareinsights.com/", doc)
                    report = json.loads(page.with_suffix(".json").read_bytes())
                    self.assertEqual(report["exit_code"], expected)

            with ZipFile(output / "classifier-fixtures.zip") as bundle:
                self.assertIsNone(bundle.testzip())
                for path in (
                    "classifier/baseline/run.json", "classifier/baseline/cohorts.csv",
                    "key-coverage/candidate/cohorts.csv", "key-coverage/candidate/metrics.json",
                    "key-coverage/candidate/run.json", "key-coverage/review.toml",
                ):
                    self.assertEqual(bundle.read(path), (EXAMPLES / path).read_bytes())

    def test_public_coverage_page_matches_cli_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            build_demo(output, "--public")
            page = (output / "coverage.html").read_text(encoding="utf-8")
            self.assertIn('rel="canonical" href="https://vxxqv.github.io/resultreview/coverage.html"', page)
            self.assertIn("misses the shared-key threshold", page)
            self.assertIn("What prevented comparison", page)
            self.assertIn("1 of 2 baseline keys (50.00%)", page)
            self.assertIn("1 of 3 candidate keys (33.33%)", page)
            self.assertIn("93.0%", page)
            self.assertIn("93.2%", page)
            self.assertIn('download="coverage.json"', page)
            self.assertNotIn("0 flagged", page)

            report = json.loads((output / "coverage.json").read_bytes())
            coverage = EXAMPLES / "key-coverage"
            cli = compare_paths(EXAMPLES / "classifier" / "baseline", coverage / "candidate", coverage / "review.toml")
            self.assertEqual(report, cli.export())
            self.assertEqual((report["version"], report["status"], report["exit_code"]), (1, "incomparable", 2))
            self.assertEqual(
                {tuple(finding["key"]): finding["status"] for finding in report["findings"]},
                {(): "improved", ("added-a",): "added", ("added-b",): "added", ("common",): "unchanged", ("rare",): "removed"},
            )
