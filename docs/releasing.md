# Release checklist

1. Update the version in `pyproject.toml` and `src/resultreview/__init__.py`. Add the changes to the changelog and update pinned quickstart references.
2. Run the test suite from a clean installation. Build the browser demo and open the regression, pass, and incomparable cases. Build the wheel from the source archive and exercise the installed entry point.
3. Verify GitHub CI for the release commit. Run the hosted smoke workflow from that same commit to check exact-SHA retrieval, report publication, and the regression verdict.
4. Verify the demo, download, and source links after the Pages workflow succeeds. Changes to the demo, package, or example fixtures on `main` publish automatically. Use the workflow's manual trigger when a release needs a separate replay.
5. Tag the tested commit with a versioned tag. Publish the wheel, source archive, SHA-256 sums, and notes that link to the verified workflows.
6. Download the published files, check the recorded hashes, and follow the public quickstart. Note any platform or schema changes in the release.

Release tags are immutable. A correction gets a new version and changelog entry.
