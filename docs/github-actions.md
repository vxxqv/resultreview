# Compare pull requests in GitHub Actions

## Read the comparison in the same job

Set the action step ID to `review`. From version 0.3 onward, the artifact contains HTML, JSON, findings CSV and JUnit XML. The outputs `${{ steps.review.outputs.junit }}` and `${{ steps.review.outputs.csv }}` point to runner-local files. Pass those paths to a test importer or upload step with `if: always()` when regressions fail the job. Check that each file exists before processing it. See [export semantics](ci-exports.md).

## Choose the base and candidate

If you produce both bundles in a single job, pass those directories to the Action. That setup is useful for benchmarks where runners need matched conditions. For a saved baseline, publish the output of a successful push. Record the actual source commit and run ID so the CLI can verify the artifact.

```yaml
- name: Record outputs produced by the push
  shell: bash
  run: |
    result-review record generated --policy review.toml \
      --run-id "$GITHUB_RUN_ID" --commit "$GITHUB_SHA" --workflow "$GITHUB_WORKFLOW" \
      --dataset holdout-v1 --evaluation evaluation-v1 \
      --run-url "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"

- uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
  with:
    name: evaluation-baseline
    path: generated
    if-no-files-found: error
```

Use the same dataset and evaluation IDs when recording a comparable candidate. Change the IDs when the inputs or evaluation procedure change. Set artifact retention to cover your usual PR review window.

## Fetch the saved push artifact

Run this in a normal `pull_request` workflow after installing the CLI. Grant `contents: read` and `actions: read` in the job. Pass the pull request's `base.sha` through an environment variable. The merge commit SHA identifies a different run.

```yaml
- name: Fetch baseline for the exact PR base
  shell: bash
  env:
    GH_TOKEN: ${{ github.token }}
    PR_BASE_SHA: ${{ github.event.pull_request.base.sha }}
  run: |
    result-review fetch-baseline --repo "$GITHUB_REPOSITORY" \
      --workflow evaluation.yml --base-sha "$PR_BASE_SHA" \
      --artifact evaluation-baseline --output results/base
```

The selector checks the most recent 100 matching workflow runs for the exact repository and commit. It takes the latest completed successful push run, then requires one current artifact with the requested name. The ZIP, manifest run ID, commit, and recorded file hashes are validated before the baseline folder appears. Supply a token with Actions read scope for the chosen repository. The provider endpoint is GitHub.com.

## Attach the result

```yaml
- name: Review the recorded candidate
  id: review
  uses: vxxqv/resultreview@v0.2.0
  with:
    baseline: results/base
    candidate: results/pr
    policy: review.toml
    fail-on-regression: "false"
    artifact-name: pr-evaluation-review
```

The Action sets up Python 3.14, adds a job summary, and exposes `status` and `artifact-url` as outputs. Use a unique name for each matrix artifact. Set `fail-on-regression` to `"true"` once the limits are established. An incomparable result fails either mode. The reader and comparison use a read-only repository token.

The [producer workflow](../.github/workflows/ci.yml) and [hosted smoke workflow](../.github/workflows/hosted-smoke.yml) are a complete pair that publish, retrieve, and compare the demo bundle. Reports embed selected data for review. Keep private bundles within their normal artifact permissions. [GitHub artifact permissions and retention](https://docs.github.com/en/rest/actions/artifacts)
