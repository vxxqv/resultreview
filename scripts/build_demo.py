"""Generate the offline browser demo from the same comparison used by the CLI."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from resultreview.cli import write_reports
from resultreview.compare import compare_paths
from resultreview.report import DEMO_CASES

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "classifier"
SITE = "https://vxxqv.github.io/resultreview/"
REPO = "https://github.com/vxxqv/resultreview"


def write_fixtures(destination: Path) -> None:
    source_files = [item for item in EXAMPLES.rglob("*") if item.is_file()]
    source_files.append(EXAMPLES.parent / "README.md")
    with ZipFile(destination / "classifier-fixtures.zip", "w", ZIP_DEFLATED) as output:
        for source in sorted(source_files):
            name = source.relative_to(EXAMPLES.parent).as_posix()
            item = ZipInfo(name)
            item.compress_type = ZIP_DEFLATED
            output.writestr(item, source.read_bytes())


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--output", type=Path, default=ROOT / "build" / "demo")
    arguments.add_argument("--public", action="store_true", help="Include project links and sharing metadata for Pages.")
    args = arguments.parse_args()
    destination = args.output
    candidates = ("candidate", "reordered", "different-data")
    for (filename, _), candidate, expected in zip(DEMO_CASES, candidates, (1, 0, 2), strict=True):
        result = compare_paths(EXAMPLES / "baseline", EXAMPLES / candidate, EXAMPLES / "review.toml")
        if result.exit_code != expected:
            raise RuntimeError(f"{candidate} returned {result.exit_code}, expected {expected}.")
        write_reports(
            result, destination / filename, demo=filename,
            demo_site=SITE if args.public else None, repository=REPO if args.public else None,
        )
    write_fixtures(destination)
    if args.public:
        shutil.copyfile(ROOT / "docs" / "demo.png", destination / "preview.png")
        (destination / ".nojekyll").touch()
    print(f"Demo built at {destination.resolve() / 'index.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
