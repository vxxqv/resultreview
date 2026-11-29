from __future__ import annotations

import json
import unittest
from decimal import Decimal
from pathlib import Path

from resultreview.compare import outcome
from resultreview.policy import Threshold

REFERENCE = Path(__file__).resolve().parents[1] / "examples" / "reference" / "thresholds.json"


class ReferenceSuiteTests(unittest.TestCase):
    def test_versioned_threshold_verdicts(self) -> None:
        suite = json.loads(REFERENCE.read_text(encoding="utf-8"))
        self.assertEqual(suite["version"], 1)
        identifiers: set[str] = set()
        for row in suite["cases"]:
            case, unit, direction, kind, tolerance, baseline, candidate, verdict, delta, limit = row
            with self.subTest(case=case):
                self.assertNotIn(case, identifiers)
                identifiers.add(case)
                threshold = Threshold(unit, direction, kind, Decimal(tolerance))
                result = outcome(Decimal(baseline), Decimal(candidate), threshold)
                self.assertEqual(result, (verdict, Decimal(delta), Decimal(limit)))
        self.assertEqual(len(identifiers), 20)


if __name__ == "__main__":
    unittest.main()
