# ResultReview

**Catch the result that got worse while the average improved.**

ResultReview compares the files produced by two CI runs. It matches CSV rows by key, checks JSON metrics against a numerical policy, and puts the original plots alongside the measured changes. One offline report shows what changed, what exceeded a limit, and which runs produced the evidence.

[Try the live demo](https://vxxqv.github.io/resultreview/) · [Download](https://github.com/vxxqv/resultreview/releases) · [GitHub Actions setup](docs/github-actions.md) · [Report feedback](https://github.com/vxxqv/resultreview/discussions)

[![CI](https://github.com/vxxqv/resultreview/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/vxxqv/resultreview/actions/workflows/ci.yml)

[![ResultReview report showing a 13-point drop in rare-class recall despite increased overall accuracy](docs/demo.png)](https://vxxqv.github.io/resultreview/)

The synthetic example rises from **93.0% to 93.2% overall accuracy** while recall for a small class drops from **74% to 61%**. ResultReview identifies the failing row, shows the 3-point limit, and links the results to the two runs. Try the harmless row reorder, the incomparable dataset, and a [low-overlap comparison](https://vxxqv.github.io/resultreview/coverage.html) where the aggregate improves but too few row keys match.

## Quickstart

ResultReview requires Python 3.11 or newer and has no runtime dependencies.

```sh
git clone https://github.com/vxxqv/resultreview.git
cd resultreview
python -m pip install https://github.com/vxxqv/resultreview/releases/download/v0.3.0/resultreview-0.3.0-py3-none-any.whl
result-review compare examples/classifier/baseline examples/classifier/candidate --policy examples/classifier/review.toml --output build/review.html
```

Add `--junit build/junit.xml --csv build/findings.csv` for a [test dashboard and spreadsheet](docs/ci-exports.md).

Open `build/review.html`. This example returns exit code `1` and writes both HTML and JSON. Replace `candidate` with `reordered` for a pass, or `different-data` for an incomparable report. To build all four browser reports, install the current checkout with `python -m pip install .`, run `python scripts/build_demo.py`, and open `build/demo/index.html`.

| Command | Use it to |
| --- | --- |
| `result-review record` | Create a run manifest with a Git commit, evaluation identity, and artifact checksums. |
| `result-review compare` | Compare two recorded directories and generate an offline report. |
| `result-review fetch-baseline` | Download and validate the named artifact from the successful GitHub push run for an exact commit. |

## Use it in CI

Start in report-only mode to review changes against tolerances on a couple of representative PRs. Enable blocking once the team agrees on the limits. The Action attaches the report before it applies the verdict.

```yaml
- uses: vxxqv/resultreview@v0.2.0
  with:
    baseline: results/base
    candidate: results/pr
    policy: review.toml
    fail-on-regression: "false"
```

See the [baseline workflow](docs/github-actions.md) for selecting the successful run for a PR's actual base commit.

## Documentation

| Page | What you can do |
| --- | --- |
| [Policy and bundle guide](docs/guide.md) | Record your own CSV, JSON, and PNG artifacts and set meaningful limits. |
| [GitHub Actions integration](docs/github-actions.md) | Publish trustworthy baselines, fetch by exact commit, and attach reports to CI. |
| [Python and R examples](docs/recipes.md) | Try classification, shared-key coverage, and latency comparisons. |
| [Report format](docs/report-format.md) | Consume stable statuses, decimal results, and provenance in automation. |
| [Troubleshooting](docs/troubleshooting.md) | Recover missing, expired, or incomparable baselines. |
| [Changelog](CHANGELOG.md) | Read versioned changes and compatibility notes. |

## Cite this software

Cite the archived source for [ResultReview 0.2.0](https://doi.org/10.5281/zenodo.24665532). [CITATION.cff](CITATION.cff) records its version, authorship, and DOI.

To develop from the current checkout, run `python -m pip install -e .` and `python -m unittest discover -s tests`. Share a small example and the comparison that you expected. [Contributing](CONTRIBUTING.md) · [Support](SUPPORT.md) · [Security](SECURITY.md) · [MIT License](LICENSE)
