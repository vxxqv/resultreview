from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
EXAMPLE = PROJECT / "examples" / "classifier"


class ActionRunnerTests(unittest.TestCase):
    def test_action_leaves_reports_for_every_comparison_verdict(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for candidate, code, verdict in (
                ("candidate", "1", "regression"),
                ("reordered", "0", "passed"),
                ("different-data", "2", "incomparable"),
            ):
                with self.subTest(candidate=candidate):
                    github_output = root / (candidate + ".env")
                    summary = root / (candidate + ".md")
                    env = {
                        **os.environ,
                        "RESULTREVIEW_ENFORCE": "false",
                        "RESULTREVIEW_BASELINE": str(EXAMPLE / "baseline"),
                        "RESULTREVIEW_CANDIDATE": str(EXAMPLE / candidate),
                        "RESULTREVIEW_POLICY": str(EXAMPLE / "review.toml"),
                        "GITHUB_OUTPUT": str(github_output),
                        "GITHUB_STEP_SUMMARY": str(summary),
                        "RUNNER_TEMP": str(root),
                        "PYTHONPATH": str(PROJECT / "src"),
                    }
                    command = [sys.executable, "-X", "utf8", str(PROJECT / "scripts" / "gha_compare.py")]
                    run = subprocess.run(command, env=env, capture_output=True, timeout=30)
                    self.assertEqual(run.returncode, 0, run.stderr)
                    outputs = dict(line.split("=", 1) for line in github_output.read_text(encoding="utf-8").splitlines())
                    self.assertEqual(outputs["ready"], "true")
                    self.assertEqual((outputs["code"], outputs["status"]), (code, verdict))
                    self.assertTrue(Path(outputs["html"]).is_file())
                    data = json.loads(Path(outputs["json"]).read_bytes())
                    self.assertEqual(data["status"], verdict)
                    self.assertIn("ResultReview", summary.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
