# Contributing

Start with a small, reproducible comparison. Include the policy, minimal baseline and candidate outputs you can share, and the expected verdict. Synthetic fixtures are preferred because they can stay in the test suite.

Run `python -m pip install -e .` and `python -m unittest discover -s tests` before submitting. If the renderer changes, build the three cases with `python scripts/build_demo.py` and try the generated report using a browser. Changes to the comparison contract should include test cases for pass, regression, or incomparable behavior as appropriate.

Keep each commit focused. Describe how you verified the change in the pull request.
