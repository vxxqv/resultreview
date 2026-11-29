# Classifier review fixtures

The 1,000 examples are synthetic. The common class has 900 items and the rare class has 100. The baseline gets 856 common and 74 rare items right. The regression candidate gets 871 common and 61 rare items right. Overall accuracy increases from 93.0% to 93.2% while rare-class recall drops from 74% to 61%.

| Candidate | Expected status | Evidence |
| --- | --- | --- |
| candidate | Regression | Rare-class recall drops 13 percentage points. The allowed drop is 3 points. |
| reordered | Pass | The underlying measurements and plot match. The CSV rows are reversed. |
| different-data | Incomparable | The candidate declares a different evaluation dataset. |

The commit hashes and run IDs in the fixtures are synthetic. Each SHA-256 artifact checksum is computed from the supplied file bytes. To regenerate the fixtures and plots, run the following from the repository root with Pillow 12.0.0 installed in a development environment.

    python examples/generate.py
