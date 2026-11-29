# Recipes

## Python classifier

The [three Python demo cases](../examples/classifier/) use the same report renderer as the CLI. [Download the demo fixtures](https://vxxqv.github.io/resultreview/classifier-fixtures.zip) to inspect the files behind the report. The 1,000 rows are synthetic. The full baseline and candidate totals are in [the example notes](../examples/README.md).

## R request latency

Use R to produce two small CSVs and ResultReview to apply a tolerable relative change. Run these commands from the checkout in a POSIX shell.

```sh
Rscript examples/r-latency/export.R baseline build/latency/base
Rscript examples/r-latency/export.R candidate build/latency/pr
commit=$(git rev-parse HEAD)
policy=examples/r-latency/review.toml
result-review record build/latency/base --policy "$policy" --run-id latency-base --commit "$commit" --workflow r-example --dataset routes-v1 --evaluation p95-v1
result-review record build/latency/pr --policy "$policy" --run-id latency-pr --commit "$commit" --workflow r-example --dataset routes-v1 --evaluation p95-v1
result-review compare build/latency/base build/latency/pr --policy "$policy" --output build/latency/review.html
```

The `summary` route goes from 100 to 112 ms, exceeding its 10 ms limit. The `export` route goes from 240 to 248 ms, within its 24 ms limit. The output is a regression with one flagged row.

## Test the numerical contract

The [versioned threshold cases](../examples/reference/thresholds.json) record 20 expected verdicts and exact deltas for directional and nondirectional policies, inclusive boundaries, relative limits, and zero and negative baselines. Run `python -m unittest discover -s tests` to check them along with the end-to-end fixtures.
