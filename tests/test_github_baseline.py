from __future__ import annotations

import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from urllib.request import Request

from resultreview.artifacts import Bundle
from resultreview.github_baseline import HTTPSRedirects, fetch_baseline, select_baseline
from resultreview.validation import InputError

REPO = "octocat/quality-example"
SHA = "a" * 40
EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "classifier" / "baseline"


def push_run(number, timestamp, **updates):
    return {
        "id": number,
        "created_at": timestamp,
        "head_sha": SHA,
        "head_repository": {"full_name": REPO},
        "status": "completed",
        "conclusion": "success",
        "event": "push",
        **updates,
    }


def archived_example(run_id="9", commit=SHA, *, change_value=False):
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w", zipfile.ZIP_DEFLATED) as archive:
        manifest = json.loads((EXAMPLE / "run.json").read_bytes())
        manifest.update(run_id=run_id, commit=commit)
        archive.writestr("run.json", json.dumps(manifest))
        for filename in manifest["artifacts"]:
            content = (EXAMPLE / filename).read_bytes()
            if change_value and filename == "metrics.json":
                content = b'{"accuracy":0.1}'
            archive.writestr(filename, content)
    return memory.getvalue()


class FakeGitHub:
    def __init__(self, archive=None):
        self.archive = archived_example() if archive is None else archive
        self.runs = [
            push_run(8, "2026-11-28T01:00:00Z"),
            push_run(1, "2026-11-29T03:00:00Z", head_sha="b" * 40),
            push_run(9, "2026-11-29T01:00:00Z"),
            push_run(10, "2026-11-29T03:00:00Z", head_repository={"full_name": "elsewhere/quality-example"}),
            push_run(11, "2026-11-29T04:00:00Z", event="pull_request"),
            push_run(12, "2026-11-29T06:00:00Z", conclusion="failure"),
        ]
        self.artifacts = [
            {"id": 49, "name": "published", "expired": True},
            {"id": 50, "name": "report", "expired": False},
            {
                "id": 51, "name": "published", "expired": False,
                "digest": "sha256:" + hashlib.sha256(self.archive).hexdigest(),
            },
        ]
        self.endpoints = []

    def entries(self, endpoint, key):
        self.endpoints.append(endpoint)
        return {"workflow_runs": self.runs, "artifacts": self.artifacts}[key]

    def read(self, endpoint, maximum):
        self.endpoints.append(endpoint)
        return self.archive


class BaselineTests(unittest.TestCase):
    def test_selection_enforces_repository_sha_event_and_success(self):
        fake = FakeGitHub()
        selected = select_baseline(fake, REPO, "ci.yml", SHA, "published")
        self.assertEqual((selected.run_id, selected.artifact_id), (9, 51))
        self.assertIn("head_sha=" + SHA, fake.endpoints[0])
        self.assertIn("/runs/9/artifacts?", fake.endpoints[1])

    def test_missing_matching_success_does_not_fall_back(self):
        fake = FakeGitHub()
        fake.runs = [push_run(1, "2026-11-29", head_sha="b" * 40)]
        with self.assertRaisesRegex(InputError, "No successful push run"):
            select_baseline(fake, REPO, "ci.yml", SHA, "published")
        self.assertEqual(len(fake.endpoints), 1)

    def test_duplicate_or_expired_artifacts_prevent_selection(self):
        fake = FakeGitHub()
        fake.artifacts.append({"id": 52, "name": "published", "expired": False})
        with self.assertRaisesRegex(InputError, "found 2"):
            select_baseline(fake, REPO, "ci.yml", SHA, "published")
        fake.artifacts = fake.artifacts[:2]
        with self.assertRaisesRegex(InputError, "found 0"):
            select_baseline(fake, REPO, "ci.yml", SHA, "published")

    def test_download_matches_manifest_and_leaves_complete_bundle(self):
        with tempfile.TemporaryDirectory() as temporary:
            dest = Path(temporary) / "baseline"
            fake = FakeGitHub()
            fetch_baseline(fake, REPO, "ci.yml", SHA, "published", dest)
            self.assertEqual(Bundle(dest).provenance.run_id, "9")
            self.assertEqual((dest / "cohorts.csv").read_bytes(), (EXAMPLE / "cohorts.csv").read_bytes())
            self.assertTrue(fake.endpoints[-1].endswith("/artifacts/51/zip"))
            with self.assertRaisesRegex(InputError, "already exists"):
                fetch_baseline(fake, REPO, "ci.yml", SHA, "published", dest)

    def test_corrupt_or_mismatched_baseline_leaves_no_output(self):
        cases = [
            (FakeGitHub(archived_example(run_id="8")), "does not match"),
            (FakeGitHub(archived_example(commit="b" * 40)), "does not match"),
            (FakeGitHub(archived_example(change_value=True)), "checksum in run.json"),
            (FakeGitHub(b"not a ZIP file"), "could not be read"),
        ]
        digest = FakeGitHub()
        digest.artifacts[-1]["digest"] = "sha256:" + "0" * 64
        cases.append((digest, "artifact digest"))
        with tempfile.TemporaryDirectory() as temporary:
            dest = Path(temporary) / "baseline"
            for fake, expected in cases:
                with self.subTest(expected=expected):
                    with self.assertRaisesRegex(InputError, expected):
                        fetch_baseline(fake, REPO, "ci.yml", SHA, "published", dest)
                    self.assertFalse(dest.exists())

    def test_authorization_is_not_copied_to_the_archive_redirect(self):
        req = Request("https://api.github.com/repos/octocat/quality-example/actions/artifacts/51/zip")
        req.add_unredirected_header("Authorization", "Bearer a-local-test-value")
        redirects = HTTPSRedirects()
        download = redirects.redirect_request(req, None, 302, "Found", {}, "https://storage.example.test/archive")
        self.assertFalse(download.has_header("Authorization"))
        with self.assertRaisesRegex(InputError, "not a plain HTTPS URL"):
            redirects.redirect_request(req, None, 302, "Found", {}, "http://storage.example.test/archive")


if __name__ == "__main__":
    unittest.main()
