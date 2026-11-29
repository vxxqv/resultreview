"""Record one synthetic bundle with the identity of a live GitHub run."""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

from resultreview.artifacts import Provenance, record_run
from resultreview.policy import load_policy

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "classifier"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("baseline", "candidate"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    env = os.environ
    run_url = f"{env['GITHUB_SERVER_URL']}/{env['GITHUB_REPOSITORY']}/actions/runs/{env['GITHUB_RUN_ID']}"
    provenance = Provenance(
        env["GITHUB_RUN_ID"], env["GITHUB_SHA"], env["GITHUB_WORKFLOW"],
        "synthetic-classifier-1000-v1", "classifier-quality-v1", run_url,
    )
    source = EXAMPLES / args.case
    shutil.copytree(source, args.output, ignore=shutil.ignore_patterns("run.json"))
    record_run(args.output, load_policy(EXAMPLES / "review.toml"), provenance)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
