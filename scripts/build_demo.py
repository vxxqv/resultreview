"""Generate the offline browser demo from the same comparison used by the CLI."""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from resultreview.cli import write_reports
from resultreview.compare import compare_paths
from resultreview.report import DEMO_CASES

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
CLASSIFIER = EXAMPLES / "classifier"
COVERAGE = EXAMPLES / "key-coverage"
COMPARISONS = {
    "index.html": (CLASSIFIER / "candidate", CLASSIFIER / "review.toml", 1),
    "reordered.html": (CLASSIFIER / "reordered", CLASSIFIER / "review.toml", 0),
    "incomparable.html": (CLASSIFIER / "different-data", CLASSIFIER / "review.toml", 2),
    "coverage.html": (COVERAGE / "candidate", COVERAGE / "review.toml", 2),
}
SITE = "https://vxxqv.github.io/resultreview/"
REPO = "https://github.com/vxxqv/resultreview"
ANALYTICS = """\
<!-- Cloudflare Web Analytics -->
<script>
  if (location.hostname === "resultreview.vercel.app") {
    const beacon = document.createElement("script");
    beacon.type = "module";
    beacon.src = "https://static.cloudflareinsights.com/beacon.min.js";
    beacon.dataset.cfBeacon = '{"token":"0f27ba9acec34c998aac2fc1b882683f"}';
    document.body.append(beacon);
  }
</script>"""


def add_demo_analytics(report: Path) -> None:
    document = report.read_text(encoding="utf-8")
    offline_policy = "script-src 'unsafe-inline'; base-uri"
    public_policy = (
        "script-src 'unsafe-inline' https://static.cloudflareinsights.com/beacon.min.js; "
        "connect-src https://cloudflareinsights.com; base-uri"
    )
    if document.count(offline_policy) != 1 or document.count("</body>") != 1:
        raise RuntimeError(f"Cannot install analytics in {report.name}: unexpected report markup.")
    document = document.replace(offline_policy, public_policy, 1)
    document = document.replace("</body>", ANALYTICS + "\n</body>", 1)
    report.write_text(document, encoding="utf-8", newline="\n")


def write_fixtures(destination: Path) -> None:
    source_files = [item for example in (CLASSIFIER, COVERAGE) for item in example.rglob("*") if item.is_file()]
    source_files.append(EXAMPLES / "README.md")
    with ZipFile(destination / "classifier-fixtures.zip", "w", ZIP_DEFLATED) as output:
        for source in sorted(source_files):
            name = source.relative_to(EXAMPLES).as_posix()
            item = ZipInfo(name)
            item.compress_type = ZIP_DEFLATED
            output.writestr(item, source.read_bytes())


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--output", type=Path, default=ROOT / "build" / "demo")
    arguments.add_argument("--public", action="store_true", help="Include project links and sharing metadata for Pages.")
    args = arguments.parse_args()
    destination = args.output
    enable_analytics = args.public and os.environ.get("VERCEL_ENV") == "production"
    if COMPARISONS.keys() != {filename for filename, _ in DEMO_CASES}:
        arguments.error("Install ResultReview from this checkout before building its demo (python -m pip install .).")
    for filename, _ in DEMO_CASES:
        candidate, policy, expected = COMPARISONS[filename]
        result = compare_paths(CLASSIFIER / "baseline", candidate, policy)
        if result.exit_code != expected:
            raise RuntimeError(f"{filename} returned {result.exit_code}, expected {expected}.")
        html, _ = write_reports(
            result, destination / filename, demo=filename,
            demo_site=SITE if args.public else None, repository=REPO if args.public else None,
        )
        if enable_analytics:
            add_demo_analytics(html)
    write_fixtures(destination)
    if args.public:
        shutil.copyfile(ROOT / "docs" / "demo.png", destination / "preview.png")
        (destination / ".nojekyll").touch()
    print(f"Demo built at {destination.resolve() / 'index.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
