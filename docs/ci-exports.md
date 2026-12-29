# Compare runs in a test dashboard or spreadsheet

```sh
result-review compare examples/classifier/baseline examples/classifier/candidate --policy examples/classifier/review.toml --output build/review.html --csv build/findings.csv --junit build/junit.xml
```

Expect exit 1 for this example. Open the HTML for plots and run identities. Keep the adjacent JSON as the original machine record. The two additional flags work independently and replace their own files on each run. Write to a fresh directory outside both bundles. If a write fails, discard that run's directory because the four writes are individually staged.

## JUnit XML

Import the XML as a test suite. The class is the rule ID. Each test name encodes the measurement label and row key as a JSON array. Repeated identities get an occurrence suffix. XML-invalid control characters in messages become the replacement character.

| Comparison | Test outcome |
| --- | --- |
| Matched measurement within policy | Pass |
| Regression | Failure with before, after, delta and limit |
| Added or removed key | Skipped |
| Incomparable | Error per input diagnostic. All partial measurements skipped |

Plots remain in HTML and JSON. A suite with no measurements or errors contains zero tests. Always preserve the process exit code since some dashboards ignore errors or empty suites.

## CSV

Use a UTF-8 CSV reader with multiline support. Check the run-level `verdict` before filtering by measurement `status`. An incomparable run may contain partial rows followed by diagnostic rows with `status=error`. Empty numeric fields mean unavailable. Parse `key_json` as an array to recover composite keys. Numerical columns use decimal text in policy units, so a rate of 0.03 is three percentage points.

Some spreadsheet applications execute formula-like strings. The exporter prefixes suspicious free-text fields with an apostrophe. Import as text and use JSON if exact original labels are needed. Treat all run data, including row keys, as potentially sensitive before publishing artifacts.
