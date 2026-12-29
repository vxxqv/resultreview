"""Run the project CLI and expose its output paths to GitHub Actions."""

from __future__ import annotations

import os
from pathlib import Path
from tempfile import mkdtemp

from resultreview.cli import main

STATUSES = {0: "passed", 1: "regression", 2: "incomparable"}


def run() -> int:
    if os.environ["RESULTREVIEW_ENFORCE"] not in {"true", "false"}:
        raise ValueError("fail-on-regression must be true or false.")
    folder = Path(mkdtemp(prefix="resultreview-", dir=os.environ["RUNNER_TEMP"]))
    html = folder / "report.html"
    result = folder / "report.json"
    csv = folder / "findings.csv"
    junit = folder / "junit.xml"
    code = main([
        "compare", os.environ["RESULTREVIEW_BASELINE"], os.environ["RESULTREVIEW_CANDIDATE"],
        "--policy", os.environ["RESULTREVIEW_POLICY"], "--output", str(html),
        "--csv", str(csv), "--junit", str(junit),
        "--summary", os.environ["GITHUB_STEP_SUMMARY"],
    ])
    ready = all(path.is_file() for path in (html, result, csv, junit))
    code = code if ready and code in STATUSES else 2
    fields = {
        "code": str(code), "status": STATUSES[code], "ready": "true" if ready else "false",
        "csv": csv.as_posix(), "junit": junit.as_posix(),
        "html": html.as_posix(), "json": result.as_posix(),
    }
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8", newline="\n") as stream:
        for key, value in fields.items():
            stream.write(f"{key}={value}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
