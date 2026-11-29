# Report format v1

The HTML report is portable and includes a JSON download. The CLI also writes the same JSON beside it. Numeric data values, deltas, and limits are serialized as decimal strings to preserve precision.

| Field | Meaning |
| --- | --- |
| `version` | Report schema version. Current reports use `1`. |
| `status`, `exit_code` | `passed` (0), `regression` (1), or `incomparable` (2). |
| `baseline`, `candidate` | Manifest identity and optional run URL. Either may be null when unavailable. |
| `policy_sha256` | Digest of the policy bytes. Null when the policy cannot be loaded. |
| `findings` | Measurements with the rule ID, source, row key, exact values, effective limit, and verdict. |
| `plots` | Image file hashes and dimensions per run, plus the byte-level change flag. |
| `errors` | Reasons that a complete comparison was impossible. |

A finding can be improved, unchanged, within tolerance, a regression, added, or removed. Structural additions and removals retain the known side and use null for the missing side. JSON metric keys are represented by an empty row key.

An incomparable report can include partial results from rules that completed successfully. Use the top-level `status` for any approval or gate. A PNG's changed flag compares bytes, so regeneration with different metadata can mark it changed.

The manifest identifies the run and confirms that the selected files match their checksums. The author of the bundle chooses the dataset and evaluation IDs. Use stable IDs tied to the actual inputs and choose a trusted baseline producer.
