# Review outputs from your CI

## Prepare two bundles

Pick one policy and two runs with the same evaluation dataset and procedure. Give the dataset and evaluation stable identifiers that change when their inputs or evaluation configuration change. Keep the bundle's original files after recording it so the checksums remain valid.

The bundled [classifier policy](../examples/classifier/review.toml) reads a JSON metric, matches two CSV rows by class, and attaches one PNG. Change the filenames, JSON path, keys, and thresholds to match your producer. From a checkout where the package is installed, a generated directory can be recorded with a command like this one.

```sh
result-review record generated --policy review.toml \
  --run-id pr-42-eval --commit "$GITHUB_SHA" --workflow classifier-quality \
  --dataset classifier-holdout-v1 --evaluation classifier-eval-v1
```

The commit must be a full Git SHA. `--run-url` can link to an HTTPS run page. `record` creates `run.json` and includes checksums for the files selected by the policy. Use `--replace` when deliberately regenerating an existing manifest.

Then compare the recorded directories.

```sh
result-review compare baseline generated --policy review.toml --output resultreview-report/report.html
```

The HTML opens offline and includes a JSON download. The CLI also saves the JSON next to it. Reports include the selected plot bytes, row keys, aggregate values, and run metadata. Check the report's contents before publishing it with a pull request or sharing it outside your team.

## Set a comparison policy

| Field | Supported values and behavior |
| --- | --- |
| `path` | JSON object keys and zero-based array indexes, in order. An empty array selects a numeric document root. |
| `keys` | One or more unique CSV columns. Values are matched as written. Row order can vary. |
| `key_changes` | `reject` by default. Added and removed rows are shown and make the result incomparable. `allow` reports those rows while comparing any shared keys. |
| `minimum_shared_fraction` | Optional number from `0` to `1`. At least this fraction of each table's keys must be shared. |
| `unit` | `number`, `rate`, `seconds`, or `milliseconds`. Rates use values from 0 to 1. For example, `0.03` in an absolute rate limit means 3 percentage points. |
| `direction` | `higher` flags a drop, `lower` flags an increase, and `either` flags changes in both directions. |
| `kind` | `absolute` applies the declared value directly. `relative` applies that fraction of the absolute baseline. A relative limit at zero is zero. |
| `plots` | Selected PNG pairs are rendered side by side. The report shows whether their file checksums changed. |

A change exactly at the limit passes. If the policy compares no JSON metrics and no shared CSV row values, the result is incomparable. Added and removed rows still appear in the report.

When table keys can legitimately change, set a minimum shared fraction alongside `key_changes = "allow"` in that table's policy.

```toml
key_changes = "allow"
minimum_shared_fraction = 0.8
```

This example requires at least 80 percent of the baseline keys and 80 percent of the candidate keys to be shared. Eight shared keys out of 10 baseline keys and 12 candidate keys would fail because candidate coverage is about 67 percent. The comparison is incomparable (exit code `2`) and still reports the shared measurements and any added or removed rows. Empty tables contribute zero coverage, so a positive minimum requires at least one shared key. Set `0` or omit the field to use the existing behavior. [Run the coverage example](recipes.md#check-which-csv-rows-still-match).

For CSVs the CLI accepts a UTF-8 header and comma-separated values. Extra columns may be present. Selected values must be finite and within the documented unit domain. Per-file input is limited to 8 MiB, with 24 MiB across the selected files in each bundle. A CSV can have up to 5,000 rows, and the complete report can contain up to 10,000 findings. PNGs have a 3 MiB file limit, a 4,096-pixel side limit, and an 8-million-pixel area limit.

Source artifacts must match the recorded SHA-256 checksums. The manifest also identifies the exact run, commit, workflow, dataset, and evaluation. An unavailable baseline, a different dataset or evaluation, a missing field, or a failed checksum is incomparable. Use a successful run at the desired base commit to recover a missing baseline.

## Connect it to GitHub Actions

Generate or download both bundles in an earlier step. The repository's [CI workflow](../.github/workflows/ci.yml) uses the composite action at its root. If you check out ResultReview into a subdirectory, use that subdirectory in the action path. The composite action sets up Python 3.14 for the job.

```yaml
- name: Attach result review
  id: compare
  uses: ./
  with:
    baseline: baseline-results
    candidate: candidate-results
    policy: review.toml
    fail-on-regression: "false"
    artifact-name: evaluation-report
```

GitHub's job summary shows the decision and a short list of findings. The `status` and `artifact-url` outputs let a workflow reference the attached report. Use a unique artifact name per matrix job. Once results have been reviewed, set `fail-on-regression` to `"true"` to make a crossed limit fail the job after the artifact is attached. Incomparable inputs fail in both modes. The action works with read-only repository contents permission.

For a saved baseline, follow [the exact-base workflow guide](github-actions.md) to select the workflow, successful push, base commit, and artifact name before the comparison step.
