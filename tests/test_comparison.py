from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from resultreview.compare import compare_paths, outcome
from resultreview.policy import Threshold

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "classifier"


class ComparisonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.policy = self.root / "review.toml"
        self.policy.write_bytes((EXAMPLES / "review.toml").read_bytes())
        self.candidate = self.root / "candidate"
        shutil.copytree(EXAMPLES / "candidate", self.candidate)
        self.baseline = EXAMPLES / "baseline"

    def compare(self):
        return compare_paths(self.baseline, self.candidate, self.policy)

    def replace(self, name: str, content: bytes, *, checksum: bool = True, side: Path | None = None) -> None:
        folder = side if side is not None else self.candidate
        (folder / name).write_bytes(content)
        if checksum:
            manifest = folder / "run.json"
            run = json.loads(manifest.read_bytes())
            run["artifacts"][name] = hashlib.sha256(content).hexdigest()
            manifest.write_text(json.dumps(run), encoding="utf-8")

    def coverage_policy(self, fraction: str | None) -> None:
        policy = (EXAMPLES / "review.toml").read_text(encoding="utf-8")
        setting = 'key_changes = "allow"'
        if fraction is not None:
            setting += f"\nminimum_shared_fraction = {fraction}"
        self.policy.write_text(policy.replace('key_changes = "reject"', setting), encoding="utf-8")

    def test_aggregate_improves_while_rare_class_regresses(self) -> None:
        comparison = self.compare()
        self.assertEqual(comparison.status, "regression")
        self.assertEqual(comparison.exit_code, 1)
        values = comparison.export()
        overall, common, rare = values["findings"]
        self.assertEqual((overall["status"], overall["before"], overall["after"]), ("improved", "0.93", "0.932"))
        self.assertEqual(common["status"], "improved")
        self.assertEqual(rare["key"], ["rare"])
        self.assertEqual((rare["status"], rare["delta"], rare["limit"]), ("regression", "-0.130000", "0.03"))
        self.assertTrue(values["plots"][0]["changed"])
        self.assertNotIn("png", values["plots"][0]["before"])

    def test_reordered_rows_pass(self) -> None:
        self.candidate = EXAMPLES / "reordered"
        result = self.compare()
        self.assertEqual(result.exit_code, 0)
        self.assertEqual({finding.status for finding in result.findings}, {"unchanged"})
        self.assertFalse(result.plots[0].changed)

    def test_different_dataset_suppresses_findings(self) -> None:
        self.candidate = EXAMPLES / "different-data"
        result = self.compare()
        self.assertEqual(result.exit_code, 2)
        self.assertIn("different dataset", result.errors[0])
        self.assertFalse(result.findings)
        self.assertIsNotNone(result.baseline)
        self.assertIsNotNone(result.candidate)

    def test_file_checksum_mismatch_is_incomparable(self) -> None:
        self.replace("metrics.json", b'{"accuracy":0.99}', checksum=False)
        result = self.compare()
        self.assertEqual(result.exit_code, 2)
        self.assertIn("checksum", result.errors[0])
        self.assertTrue(all(finding.group != "Metrics" for finding in result.findings))

    def test_duplicate_json_key_is_rejected(self) -> None:
        self.replace("metrics.json", b'{"accuracy":0.93,"accuracy":0.99}')
        self.assertIn("duplicate JSON key", self.compare().errors[0])

    def test_nonfinite_json_is_rejected(self) -> None:
        self.replace("metrics.json", b'{"accuracy":NaN}')
        self.assertIn("nonfinite", self.compare().errors[0])

    def test_missing_required_metric_is_incomparable(self) -> None:
        self.replace("metrics.json", b'{"correct":932}')
        self.assertIn("does not contain JSON path", self.compare().errors[0])

    def test_required_metric_boolean_is_rejected(self) -> None:
        self.replace("metrics.json", b'{"accuracy":true}')
        self.assertIn("finite decimal", self.compare().errors[0])

    def test_rate_outside_unit_interval_is_incomparable(self) -> None:
        self.replace("metrics.json", b'{"accuracy":93.2}')
        self.assertIn("between 0 and 1", self.compare().errors[0])

    def test_bad_header_and_duplicate_keys_are_rejected(self) -> None:
        for invalid, reason in (
            (b"class,recall,recall\nrare,0.61,0.61\n", "duplicate header"),
            (b"class,recall\nrare,0.61\nrare,0.62\n", "duplicate key"),
            (b"class,precision\nrare,0.61\n", "missing columns"),
            (b"class,recall\nrare,0.61,extra\n", "has 3 fields"),
        ):
            with self.subTest(reason=reason):
                self.replace("cohorts.csv", invalid)
                result = self.compare()
                self.assertEqual(result.exit_code, 2)
                self.assertIn(reason, result.errors[0])

    def test_key_mismatch_preserves_added_and_removed_rows(self) -> None:
        self.replace("cohorts.csv", b"class,recall\nnew,0.5\ncommon,0.951111\n")
        result = self.compare()
        self.assertEqual(result.exit_code, 2)
        changes = {finding.key: finding.status for finding in result.findings}
        self.assertEqual((changes[("new",)], changes[("rare",)]), ("added", "removed"))
        policy = self.policy.read_text(encoding="utf-8").replace('key_changes = "reject"', 'key_changes = "allow"')
        self.policy.write_text(policy, encoding="utf-8")
        self.assertEqual(self.compare().exit_code, 0)

    def test_allow_key_changes_requires_some_paired_measurements(self) -> None:
        self.policy.write_text(
            'version = 1\nname = "CSV only"\n'
            '[[tables]]\n'
            'id = "class-recall"\nlabel = "Recall by class"\nfile = "cohorts.csv"\n'
            'keys = ["class"]\nkey_changes = "allow"\n'
            '[[tables.columns]]\n'
            'name = "recall"\nlabel = "Recall"\n'
            'threshold = { unit = "rate", direction = "higher", kind = "absolute", value = 0.03 }\n',
            encoding="utf-8",
        )
        self.replace("cohorts.csv", b"class,recall\nnew,0.5\n")
        result = self.compare()
        self.assertEqual((result.status, result.exit_code), ("incomparable", 2))
        self.assertIn("no paired numerical measurements", result.errors[0])
        self.assertEqual(
            {row.key: row.status for row in result.findings},
            {("common",): "removed", ("rare",): "removed", ("new",): "added"},
        )

        self.replace("cohorts.csv", b"class,recall\nnew,0.5\ncommon,0.951111\n")
        result = self.compare()
        self.assertEqual(result.exit_code, 0)
        self.assertEqual({row.key: row.status for row in result.findings}[("common",)], "unchanged")

    def test_minimum_shared_fraction_checks_both_sides_and_keeps_findings(self) -> None:
        self.replace("cohorts.csv", b"class,recall\ncommon,0.951111\nnew,0.82\nnewer,0.88\n")
        self.coverage_policy(None)
        self.assertEqual(self.compare().exit_code, 0)

        self.coverage_policy("0.5")
        result = self.compare()
        self.assertEqual((result.status, result.exit_code), ("incomparable", 2))
        self.assertIn("at least 50% shared row keys on each side", result.errors[0])
        self.assertIn("1 of 2 baseline keys (50.00%)", result.errors[0])
        self.assertIn("1 of 3 candidate keys (33.33%)", result.errors[0])
        self.assertEqual(result.export()["version"], 1)
        self.assertEqual(
            {row.key: row.status for row in result.findings},
            {(): "improved", ("common",): "unchanged", ("new",): "added", ("newer",): "added", ("rare",): "removed"},
        )

        reversed_result = compare_paths(self.candidate, self.baseline, self.policy)
        self.assertEqual(reversed_result.exit_code, 2)
        self.assertIn("1 of 3 baseline keys (33.33%)", reversed_result.errors[0])
        self.assertIn("1 of 2 candidate keys (50.00%)", reversed_result.errors[0])

    def test_minimum_shared_fraction_uses_the_exact_boundary(self) -> None:
        self.replace("cohorts.csv", b"class,recall\nrare,0.74\ncommon,0.951111\nadded,0.8\n")
        for fraction, code in (
            ("0.666666666666666666666666666666666666666666666666666666666666", 0),
            ("0.666666666666666666666666666666666666666666666666666666666667", 2),
        ):
            with self.subTest(fraction=fraction):
                self.coverage_policy(fraction)
                self.assertEqual(self.compare().exit_code, code)

        self.replace("cohorts.csv", b"class,recall\ncommon,0.951111\nnew,0.85\n")
        self.coverage_policy("0.50")
        self.assertEqual(self.compare().exit_code, 0)

    def test_minimum_shared_fraction_handles_empty_and_disjoint_tables(self) -> None:
        self.baseline = self.root / "baseline"
        shutil.copytree(EXAMPLES / "baseline", self.baseline)
        self.replace("cohorts.csv", b"class,recall\n", side=self.baseline)
        for candidate, counts in (
            (b"class,recall\n", "0 of 0 candidate keys (0.00%)"),
            (b"class,recall\nnovel,0.82\n", "0 of 1 candidate keys (0.00%)"),
        ):
            with self.subTest(candidate=candidate):
                self.replace("cohorts.csv", candidate)
                self.coverage_policy("0.01")
                result = self.compare()
                self.assertEqual(result.exit_code, 2)
                self.assertIn("0 of 0 baseline keys (0.00%)", result.errors[0])
                self.assertIn(counts, result.errors[0])
                self.coverage_policy("0")
                self.assertEqual(self.compare().exit_code, 0)

        self.replace("cohorts.csv", b"class,recall\ncommon,0.951111\n", side=self.baseline)
        self.coverage_policy("0.01")
        self.assertIn("0 of 1 baseline keys (0.00%) and 0 of 1 candidate keys (0.00%)", self.compare().errors[0])

    def test_minimum_shared_fraction_preserves_regression_when_coverage_passes(self) -> None:
        self.coverage_policy("1")
        result = self.compare()
        self.assertEqual((result.status, result.exit_code), ("regression", 1))
        self.assertFalse(result.errors)

    def test_minimum_shared_fraction_rejects_invalid_numbers(self) -> None:
        for fraction in ("-0.01", "1.01", "true", '"0.9"', "inf", "nan"):
            with self.subTest(fraction=fraction):
                self.coverage_policy(fraction)
                result = self.compare()
                self.assertEqual(result.exit_code, 2)
                self.assertIn("minimum_shared_fraction", result.errors[0])

    def test_policy_rejects_parent_artifact_paths(self) -> None:
        policy = self.policy.read_text(encoding="utf-8").replace('file = "metrics.json"', 'file = "../metrics.json"')
        self.policy.write_text(policy, encoding="utf-8")
        self.assertIn("relative file path", self.compare().errors[0])

    def test_manifest_version_and_hashes_are_required(self) -> None:
        manifest = self.candidate / "run.json"
        manifest.write_text('{"version": 1}', encoding="utf-8")
        result = self.compare()
        self.assertEqual(result.exit_code, 2)
        self.assertIn("missing", result.errors[0])

    def test_missing_cli_input_directory_has_distinct_error(self) -> None:
        self.candidate = self.root / "unavailable"
        result = self.compare()
        self.assertEqual(result.exit_code, 2)
        self.assertIn("Candidate", result.errors[0])

    def test_png_truncation_is_detected_even_with_matching_checksum(self) -> None:
        self.replace("recall.png", (self.candidate / "recall.png").read_bytes()[:-10])
        self.assertIn("invalid PNG container", self.compare().errors[0])

    def test_tolerance_boundary_is_inclusive(self) -> None:
        limit = Threshold("rate", "higher", "absolute", Decimal("0.03"))
        self.assertEqual(outcome(Decimal(".74"), Decimal(".71"), limit)[0], "within-tolerance")
        self.assertEqual(outcome(Decimal(".74"), Decimal(".7099999"), limit)[0], "regression")

    def test_relative_zero_baseline_and_direction(self) -> None:
        limit = Threshold("number", "lower", "relative", Decimal(".05"))
        self.assertEqual(outcome(Decimal(0), Decimal(0), limit)[0], "unchanged")
        self.assertEqual(outcome(Decimal(0), Decimal(".00001"), limit)[0], "regression")
        self.assertEqual(outcome(Decimal(100), Decimal(105), limit)[0], "within-tolerance")
        self.assertEqual(outcome(Decimal(100), Decimal(-20), limit)[0], "improved")


if __name__ == "__main__":
    unittest.main()
