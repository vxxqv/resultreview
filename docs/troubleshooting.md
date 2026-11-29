# Troubleshooting

| Symptom | What to check |
| --- | --- |
| No successful push run for the base SHA | Open Actions on the base branch and wait for its push workflow to finish. Use the PR base SHA. A PR check on a temporary merge commit is a separate run. |
| Artifact missing or expired | Check the artifact name and retention on the newest successful push run. Rerun that producer to refresh the bundle. |
| GitHub returns 401, 403, or 404 | Confirm the repository and workflow filename. Give `GH_TOKEN` a valid Actions read permission in the selected repository. Download URLs need normal GitHub access. |
| Manifest identity differs from the selected run | Record the producer's `GITHUB_SHA` and `GITHUB_RUN_ID` at export time. Upload the new manifest with the current files. |
| Two runs use different evaluation or dataset IDs | Compare matching inputs and evaluation settings. Update an ID only when it accurately describes the input. |
| Artifact checksum no longer matches | Record the finished artifacts after generation. Keep them unchanged through download. |
| A value looks inconsistent with the report's tolerance | Check that rate inputs are fractions from 0 to 1, and inspect the exact decimal values in the JSON. Scope the policy to the direction and limit that matter. |
| The Action reports a regression without failing CI | Set `fail-on-regression` to `"true"` when the policy should block a job. |
| A changed plot still looks the same | The PNG check reports a file change. Re-encoding or metadata changes can alter bytes. Compare the images and apply verdicts to the numeric evidence. |

For help, include your ResultReview version, the comparison's top-level status, and a small synthetic or shareable bundle. See [where to ask](../SUPPORT.md).
