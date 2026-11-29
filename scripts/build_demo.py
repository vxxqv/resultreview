"""Generate the offline browser demo from the same comparison used by the CLI."""

from __future__ import annotations

import argparse
from pathlib import Path

from resultreview.cli import write_reports
from resultreview.compare import compare_paths
from resultreview.report import DEMO_CASES

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples" / "classifier"


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--output", type=Path, default=ROOT / "build" / "demo")
    destination = arguments.parse_args().output
    candidates = ("candidate", "reordered", "different-data")
    for (filename, _), candidate, expected in zip(DEMO_CASES, candidates, (1, 0, 2), strict=True):
        result = compare_paths(EXAMPLES / "baseline", EXAMPLES / candidate, EXAMPLES / "review.toml")
        if result.exit_code != expected:
            raise RuntimeError(f"{candidate} returned {result.exit_code}, expected {expected}.")
        write_reports(result, destination / filename, demo=filename)
    print(f"Demo built at {destination.resolve() / 'index.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
