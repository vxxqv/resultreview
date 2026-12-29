"""Check every destination before creating the first report."""

from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from .validation import InputError


def validate_paths(paths: list[Path], sources: list[Path], policy: Path) -> None:
    resolved = [path.resolve() for path in paths]
    for path in resolved:
        if path == policy.resolve() or any(path.is_relative_to(root.resolve()) for root in sources):
            raise InputError("Write reports and summaries outside the input bundles and policy file.")
        if path.exists() and not path.is_file():
            raise InputError(f"Expected a file destination: {path}")
        if any(parent.exists() and not parent.is_dir() for parent in path.parents):
            raise InputError(f"Cannot create a directory for {path}.")
    for left, right in combinations(resolved, 2):
        if left.is_relative_to(right) or right.is_relative_to(left):
            raise InputError("Report paths must be distinct and cannot contain each other.")


def publish(path: Path, data: bytes) -> None:
    path.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(prefix=".resultreview-", dir=path.parent) as staging:
        temporary = Path(staging) / "output"
        temporary.write_bytes(data)
        temporary.replace(path)
