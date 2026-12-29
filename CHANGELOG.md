# Changelog

## 0.3.0

- Export numerical comparisons as JUnit XML and findings CSV using `--junit` and `--csv`. Input errors remain distinct from regressions.
- Attach both files to GitHub Actions reviews and expose their local paths to later steps.
- Check conflicting output paths before writing reports. Existing verdicts and CLI exit codes are unchanged.

## 0.2.1

- Show the low-overlap case in the browser demo, with the original CSVs and a report that explains which row keys did not match.
- Rebuild the demo when comparison code or its fixtures change.

## 0.2.0

- Add `minimum_shared_fraction` to keyed CSV rules. ResultReview reports an incomparable result when either run has too few shared row keys and retains the measurements and key changes in the report.
- Report the shared counts and percentages for both runs. The policy decision uses the exact configured fraction.
- Add a [runnable coverage example](docs/recipes.md#check-which-csv-rows-still-match) where overall accuracy improves and a class disappears from the candidate export.

Existing policies keep their behavior. Report, manifest, and policy schemas remain at version 1.

## 0.1.1 · 29 November 2026

- Require at least one paired numerical measurement for a passing comparison. Reports still show added and removed rows when the result is incomparable.

## 0.1.0 · 29 November 2026

- Record run manifests with source commits, evaluation identity, and SHA-256 checksums.
- Compare keyed CSV results and JSON metrics using directional absolute or relative limits. View selected PNGs alongside the measurements.
- Fetch the latest successful GitHub push artifact for an exact base SHA and verify the run identity and hashes.
- Generate portable HTML and JSON, and attach both as a GitHub Actions artifact in report-only or blocking mode.
- Try three browser cases, 20 numerical reference cases, and examples produced by Python and R.

This is the first public version. Run manifests, policy files, and reports use schema version 1.
