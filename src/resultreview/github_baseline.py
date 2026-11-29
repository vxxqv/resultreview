"""Retrieve a verified baseline from an exact GitHub workflow run."""

from __future__ import annotations

import hashlib
import io
import re
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .artifacts import Bundle, FULL_SHA, MAX_BUNDLE_BYTES
from .validation import InputError, MAX_FILE_BYTES, label, parse_json, relative_file

API = "https://api.github.com"
MAX_API_BYTES = 4 * 1024 * 1024
MAX_ARCHIVE_BYTES = 28 * 1024 * 1024
REPOSITORY_NAME = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+")
WORKFLOW_NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}")


class HTTPSRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        redirect = urlsplit(newurl)
        if redirect.scheme != "https" or not redirect.hostname or redirect.username is not None:
            raise InputError("GitHub returned a download redirect that was not a plain HTTPS URL.")
        return super().redirect_request(request, fp, code, message, headers, newurl)


class GitHub:
    def __init__(self, token: str | None) -> None:
        self.token = token
        self.opener = build_opener(HTTPSRedirects())

    def read(self, endpoint: str, maximum: int) -> bytes:
        if not endpoint.startswith("/repos/"):
            raise ValueError("Expected a repository API endpoint.")
        request = Request(
            API + endpoint,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "ResultReview"},
        )
        if self.token:
            # The archive redirect uses a signed URL and does not need our token.
            request.add_unredirected_header("Authorization", f"Bearer {self.token}")
        try:
            with self.opener.open(request, timeout=25) as response:
                data = response.read(maximum + 1)
        except HTTPError as exc:
            hint = " Check token access and the workflow or artifact name." if exc.code in {401, 403, 404} else ""
            raise InputError(f"GitHub returned HTTP {exc.code} when reading the baseline.{hint}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise InputError("The GitHub baseline request did not complete.") from exc
        if len(data) > maximum:
            raise InputError("GitHub response exceeds the baseline size limit.")
        return data

    def entries(self, endpoint: str, key: str) -> list[dict]:
        payload = parse_json(self.read(endpoint, MAX_API_BYTES), "GitHub API response")
        values = payload.get(key) if isinstance(payload, dict) else None
        if not isinstance(values, list) or any(not isinstance(value, dict) for value in values):
            raise InputError(f"GitHub returned an invalid {key} list.")
        return values


@dataclass(frozen=True)
class Baseline:
    repository: str
    commit: str
    run_id: int
    artifact_id: int
    digest: str | None


def positive_id(value: object, kind: str) -> int:
    if type(value) is not int or value <= 0:
        raise InputError(f"GitHub returned an invalid {kind} ID.")
    return value


def select_baseline(client: GitHub, repository: str, workflow: str, commit: str, name: str) -> Baseline:
    if not REPOSITORY_NAME.fullmatch(repository) or repository.rsplit("/", 1)[-1] in {".", ".."}:
        raise InputError("Repository must use the format owner/name.")
    if not WORKFLOW_NAME.fullmatch(workflow) or workflow in {".", ".."}:
        raise InputError("Workflow must be a GitHub workflow ID or filename.")
    if not FULL_SHA.fullmatch(commit):
        raise InputError("Base commit must be a full 40-character Git SHA.")
    commit = commit.lower()
    artifact_name = label(name, "GitHub artifact name")
    repo_path = f"/repos/{repository}/actions"
    parameters = urlencode({"head_sha": commit, "status": "success", "event": "push", "per_page": 100})
    runs = client.entries(f"{repo_path}/workflows/{quote(workflow, safe='')}/runs?{parameters}", "workflow_runs")
    candidates = []
    for run in runs:
        head_repo = run.get("head_repository")
        if not isinstance(head_repo, dict) or str(head_repo.get("full_name", "")).casefold() != repository.casefold():
            continue
        if (
            str(run.get("head_sha", "")).lower() == commit
            and run.get("status") == "completed"
            and run.get("conclusion") == "success"
            and run.get("event") == "push"
        ):
            run_id = positive_id(run.get("id"), "workflow run")
            candidates.append((str(run.get("created_at", "")), run_id))
    if not candidates:
        raise InputError(f"No successful push run for {workflow} at {commit}.")
    _, run_id = max(candidates)
    parameters = urlencode({"name": artifact_name, "per_page": 100})
    artifacts = client.entries(f"{repo_path}/runs/{run_id}/artifacts?{parameters}", "artifacts")
    matches = [
        artifact for artifact in artifacts
        if artifact.get("name") == artifact_name and artifact.get("expired") is False
    ]
    if len(matches) != 1:
        raise InputError(f"Expected one current artifact named {artifact_name!r} in run {run_id}, found {len(matches)}.")
    artifact = matches[0]
    size = artifact.get("size_in_bytes")
    if type(size) is int and size > MAX_ARCHIVE_BYTES:
        raise InputError("GitHub artifact exceeds the 28 MiB archive limit.")
    digest = artifact.get("digest")
    if digest is not None and (not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)):
        raise InputError("GitHub returned an unsupported artifact digest.")
    return Baseline(repository, commit, run_id, positive_id(artifact.get("id"), "artifact"), digest)


def unpack(archive: bytes, target: Path) -> None:
    """Expand a bounded ZIP into a newly created staging directory."""
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            entries = bundle.infolist()
            if not 1 <= len(entries) <= 256:
                raise InputError("Baseline archives must have 1 to 256 entries.")
            seen: set[str] = set()
            size = 0
            for entry in entries:
                name = relative_file(entry.filename.rstrip("/"), "ZIP entry name")
                key = name.casefold()
                if key in seen or stat.S_ISLNK(entry.external_attr >> 16):
                    raise InputError("Baseline ZIP contains duplicate paths or symbolic links.")
                seen.add(key)
                destination = target / name
                if entry.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                size += entry.file_size
                if entry.file_size > MAX_FILE_BYTES or size > MAX_BUNDLE_BYTES + 64 * 1024:
                    raise InputError("Baseline ZIP exceeds the file or bundle size limit.")
                destination.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(entry) as handle:
                    content = handle.read(entry.file_size + 1)
                if len(content) != entry.file_size:
                    raise InputError("Baseline ZIP entry has an inconsistent size.")
                with destination.open("xb") as handle:
                    handle.write(content)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError) as exc:
        raise InputError("Baseline ZIP could not be read or safely expanded.") from exc


def fetch_baseline(
    client: GitHub, repository: str, workflow: str, commit: str, artifact: str, destination: Path,
) -> Baseline:
    if destination.exists() or destination.is_symlink():
        raise InputError("The baseline destination already exists. Use a new directory.")
    baseline = select_baseline(client, repository, workflow, commit, artifact)
    endpoint = f"/repos/{baseline.repository}/actions/artifacts/{baseline.artifact_id}/zip"
    archive = client.read(endpoint, MAX_ARCHIVE_BYTES)
    if baseline.digest and "sha256:" + hashlib.sha256(archive).hexdigest() != baseline.digest:
        raise InputError("Baseline archive checksum differs from GitHub's artifact digest.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".resultreview-baseline-", dir=destination.parent) as staging:
        target = Path(staging) / "bundle"
        target.mkdir()
        unpack(archive, target)
        bundle = Bundle(target)
        if bundle.provenance.commit != baseline.commit or bundle.provenance.run_id != str(baseline.run_id):
            raise InputError("Baseline run.json does not match the selected GitHub run and base commit.")
        for name in bundle.hashes:
            bundle.file(name)
        if destination.exists() or destination.is_symlink():
            raise InputError("The baseline destination already exists. Use a new directory.")
        target.rename(destination)
    return baseline
