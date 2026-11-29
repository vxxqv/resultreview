# Classifier review fixtures

The 1,000 examples are synthetic. The common class has 900 items and the rare class has 100. The baseline gets 856 common and 74 rare items right. The regression candidate gets 871 common and 61 rare items right. Overall accuracy increases from 93.0% to 93.2% while rare-class recall drops from 74% to 61%.

| Candidate | Expected status | Evidence |
| --- | --- | --- |
| candidate | Regression | Rare-class recall drops 13 percentage points. The allowed drop is 3 points. |
| reordered | Pass | The underlying measurements and plot match. The CSV rows are reversed. |
| different-data | Incomparable | The candidate declares a different evaluation dataset. |

The commit hashes and run IDs in the fixtures are synthetic. Each SHA-256 artifact checksum is computed from the supplied file bytes. To regenerate the fixtures and plots, run the following from the repository root with Pillow 12.0.0 installed in a development environment.

    python examples/generate.py

## Low row overlap

This case reuses the classifier baseline. The candidate keeps `common`, removes `rare`, and adds two keys. One shared key covers 50% of the baseline and 33.33% of the candidate, so the 50% minimum fails on the candidate side. The aggregate accuracy still rises from 93.0% to 93.2%.

With ResultReview 0.2.0 installed, run this from the folder containing `classifier/` and `key-coverage/`.

    result-review compare classifier/baseline key-coverage/candidate --policy key-coverage/review.toml --output coverage.html

The command exits `2` and writes both `coverage.html` and `coverage.json`.
