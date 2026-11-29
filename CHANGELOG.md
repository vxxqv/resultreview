# Changelog

## 0.1.1 · 29 November 2026

- Require at least one paired numerical measurement for a passing comparison. Reports still show added and removed rows when the result is incomparable.

## 0.1.0 · 29 November 2026

- Record run manifests with source commits, evaluation identity, and SHA-256 checksums.
- Compare keyed CSV results and JSON metrics using directional absolute or relative limits. View selected PNGs alongside the measurements.
- Fetch the latest successful GitHub push artifact for an exact base SHA and verify the run identity and hashes.
- Generate portable HTML and JSON, and attach both as a GitHub Actions artifact in report-only or blocking mode.
- Try three browser cases, 20 numerical reference cases, and examples produced by Python and R.

This is the first public version. Run manifests, policy files, and reports use schema version 1.
