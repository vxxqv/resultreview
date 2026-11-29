from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import struct
import zlib
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import urlsplit

from .policy import Policy, TableRule
from .validation import InputError, label, parse_json, read_limited, record, relative_file, utf8

MAX_BUNDLE_BYTES = 24 * 1024 * 1024
MAX_IMAGE_BYTES = 3 * 1024 * 1024
MAX_IMAGE_PIXELS = 8_000_000
MAX_TABLE_ROWS = 5_000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
FULL_SHA = re.compile(r"[a-fA-F0-9]{40}")
SHA256 = re.compile(r"[a-fA-F0-9]{64}")


@dataclass(frozen=True)
class Provenance:
    run_id: str
    commit: str
    workflow: str
    dataset: str
    evaluation: str
    run_url: str | None = None


@dataclass(frozen=True)
class Image:
    png: bytes
    sha256: str
    width: int
    height: int


def run_url(value: Any) -> str:
    url = label(value, "run_url", limit=500)
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise InputError("run_url must be an HTTPS address.") from exc
    if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or any(c.isspace() for c in url):
        raise InputError("run_url must be an HTTPS address without credentials.")
    return url


def manifest(data: bytes) -> tuple[Provenance, dict[str, str]]:
    fields = record(
        parse_json(data, "run.json"), "run.json",
        required=("version", "run_id", "commit", "workflow", "dataset", "evaluation", "artifacts"),
        optional=("run_url",),
    )
    if type(fields["version"]) is not int or fields["version"] != 1:
        raise InputError("run.json version must be 1.")
    commit = label(fields["commit"], "commit", limit=40)
    if not FULL_SHA.fullmatch(commit):
        raise InputError("run.json commit must be a full 40-character Git SHA.")
    provenance = Provenance(
        label(fields["run_id"], "run_id"), commit.lower(), label(fields["workflow"], "workflow"),
        label(fields["dataset"], "dataset"), label(fields["evaluation"], "evaluation"),
        run_url(fields["run_url"]) if "run_url" in fields else None,
    )
    files = fields["artifacts"]
    if not isinstance(files, dict) or not 1 <= len(files) <= 128:
        raise InputError("run.json artifacts must contain between 1 and 128 file checksums.")
    hashes = {}
    canonical_names: set[str] = set()
    for name, digest in files.items():
        name = relative_file(name, "Artifact name")
        if name.casefold() in canonical_names or name.casefold() == "run.json":
            raise InputError("run.json artifact paths must be distinct and exclude run.json.")
        if not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise InputError(f"run.json checksum for {name} is not SHA-256.")
        hashes[name] = digest.lower()
        canonical_names.add(name.casefold())
    return provenance, hashes


def run_directory(root: Path) -> Path:
    try:
        root = root.resolve()
    except (OSError, RuntimeError) as exc:
        raise InputError("Run directory could not be resolved.") from exc
    if not root.is_dir():
        raise InputError("Run directory could not be found.")
    return root


def artifact_location(root: Path, name: str) -> Path:
    try:
        result = (root / name).resolve()
    except (OSError, RuntimeError) as exc:
        raise InputError(f"{name} could not be resolved.") from exc
    if not result.is_relative_to(root):
        raise InputError(f"{name} resolves outside the run directory.")
    return result


def record_run(root: Path, policy: Policy, provenance: Provenance, *, replace: bool = False) -> Path:
    root = run_directory(root)
    files = {rule.file for rule in (*policy.metrics, *policy.tables, *policy.plots)}
    if any(file.casefold() == "run.json" for file in files):
        raise InputError("The comparison policy cannot select run.json as a result artifact.")
    hashes = {}
    total_bytes = 0
    for name in sorted(files):
        content = read_limited(artifact_location(root, name), name)
        total_bytes += len(content)
        if total_bytes > MAX_BUNDLE_BYTES:
            raise InputError("Selected artifacts exceed the 24 MiB bundle limit.")
        hashes[name] = hashlib.sha256(content).hexdigest()

    details = {key: value for key, value in asdict(provenance).items() if value is not None}
    fields = {"version": 1, **details, "artifacts": hashes}
    data = (json.dumps(fields, ensure_ascii=True, indent=2) + "\n").encode("utf-8")
    manifest(data)
    path = root / "run.json"
    if replace:
        with TemporaryDirectory(prefix=".run-", dir=root) as temporary:
            source = Path(temporary) / "run.json"
            source.write_bytes(data)
            source.replace(path)
    else:
        try:
            handle = path.open("xb")
        except FileExistsError as exc:
            raise InputError("run.json already exists. Use --replace to regenerate it.") from exc
        try:
            with handle:
                handle.write(data)
        except OSError:
            path.unlink(missing_ok=True)
            raise
    return path


class Bundle:
    def __init__(self, root: Path) -> None:
        self.root = run_directory(root)
        location = artifact_location(self.root, "run.json")
        self.provenance, self.hashes = manifest(read_limited(location, "run.json", 64 * 1024))
        self._files: dict[str, bytes] = {}
        self._json_values: dict[str, Any] = {}
        self._bytes_read = 0

    def file(self, name: str) -> bytes:
        if name not in self._files:
            if name not in self.hashes:
                raise InputError(f"{name} has no checksum in run.json.")
            data = read_limited(artifact_location(self.root, name), name)
            if hashlib.sha256(data).hexdigest() != self.hashes[name]:
                raise InputError(f"{name} does not match the SHA-256 checksum in run.json.")
            self._bytes_read += len(data)
            if self._bytes_read > MAX_BUNDLE_BYTES:
                raise InputError("Selected artifacts exceed the 24 MiB bundle limit.")
            self._files[name] = data
        return self._files[name]

    def metric(self, name: str, path: tuple[str | int, ...]) -> Any:
        if name not in self._json_values:
            self._json_values[name] = parse_json(self.file(name), name)
        value = self._json_values[name]
        for part in path:
            if isinstance(part, str) and isinstance(value, dict) and part in value:
                value = value[part]
            elif type(part) is int and isinstance(value, list) and part < len(value):
                value = value[part]
            else:
                raise InputError(f"{name} does not contain JSON path {list(path)!r}.")
        return value

    def table(self, rule: TableRule) -> dict[tuple[str, ...], dict[str, str]]:
        columns = (*rule.keys, *(column.name for column in rule.columns))
        rows = {}
        reader = csv.reader(io.StringIO(utf8(self.file(rule.file), rule.file), newline=""), strict=True)
        try:
            header = next(reader, [])
            if len(header) != len(set(header)) or any(not name for name in header):
                raise InputError(f"{rule.file} has blank or duplicate header names.")
            missing = [name for name in columns if name not in header]
            if missing:
                raise InputError(f"{rule.file} is missing columns {', '.join(missing)}.")
            positions = {name: header.index(name) for name in columns}
            for number, row in enumerate(reader, start=1):
                if number > MAX_TABLE_ROWS:
                    raise InputError(f"{rule.file} exceeds the {MAX_TABLE_ROWS:,}-row limit.")
                if len(row) != len(header):
                    raise InputError(f"{rule.file} row {number + 1} has {len(row)} fields. Expected {len(header)}.")
                key = tuple(label(row[positions[name]], f"{rule.file} row {number + 1} key") for name in rule.keys)
                if key in rows:
                    raise InputError(f"{rule.file} contains duplicate key {key!r}.")
                rows[key] = {column.name: row[positions[column.name]] for column in rule.columns}
        except csv.Error as exc:
            raise InputError(f"{rule.file} has invalid CSV near line {reader.line_num}.") from exc
        return rows

    def png(self, name: str) -> Image:
        data = self.file(name)
        if len(data) > MAX_IMAGE_BYTES or not data.startswith(PNG_SIGNATURE):
            raise InputError(f"{name} must be a PNG of at most 3 MiB.")
        index = len(PNG_SIGNATURE)
        dimensions = None
        found_data = False
        while index + 12 <= len(data):
            size, kind = struct.unpack_from(">I4s", data, index)
            end = index + 12 + size
            if end > len(data):
                break
            payload = data[index + 8:end - 4]
            trailer = struct.unpack_from(">I", data, end - 4)[0]
            if zlib.crc32(kind + payload) != trailer:
                break
            if dimensions is None:
                if kind != b"IHDR" or size != 13:
                    break
                width, height = struct.unpack_from(">II", payload)
                if not width or not height or width > 4096 or height > 4096 or width * height > MAX_IMAGE_PIXELS:
                    raise InputError(f"{name} exceeds the PNG dimension limit.")
                dimensions = width, height
            elif kind == b"IHDR":
                break
            if kind == b"IDAT" and size:
                found_data = True
            if kind == b"IEND":
                if size == 0 and end == len(data) and found_data:
                    return Image(data, self.hashes[name], *dimensions)
                break
            index = end
        raise InputError(f"{name} has an invalid PNG container.")
