"""The tag workflow reuses a windows-pc build of the same commit."""
from __future__ import annotations

import os
import stat
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "packaging" / "find_windows_pc_run.sh"


def _fake_gh(directory: Path) -> None:
    path = directory / "gh"
    path.write_text(
        textwrap.dedent(
            """\
            #!/bin/bash
            url=""
            for arg in "$@"; do url="$arg"; done
            if [[ "$url" == *"/actions/runs/"* && "$url" != *"workflows/"* ]]; then
              cat "$GH_FIXTURE_RUN"
            else
              cat "$GH_FIXTURE_LIST"
            fi
            """
        ),
        encoding="utf-8",
    )
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _run(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    merged.update(env)
    return subprocess.run(
        ["bash", str(SCRIPT)],
        capture_output=True,
        text=True,
        env=merged,
        check=False,
    )


class FindWindowsPcRunTests(unittest.TestCase):
    def test_branch_pushes_build_instead_of_reusing(self) -> None:
        result = _run({"GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/heads/windows-pc"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reuse=false", result.stdout)
        self.assertIn("run_id=", result.stdout)

    def test_successful_windows_pc_run_is_reused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _fake_gh(root)
            listing = root / "list.json"
            listing.write_text(
                '{"workflow_runs":[{"id":49763061293,"status":"completed","conclusion":"success",'
                '"head_sha":"ce332e5","event":"push","head_branch":"windows-pc",'
                '"created_at":"2026-12-16T09:00:00Z"}]}',
                encoding="utf-8",
            )
            result = _run({
                "PATH": f"{root}:{os.environ['PATH']}",
                "GH_FIXTURE_LIST": str(listing),
                "GH_FIXTURE_RUN": str(listing),
                "GITHUB_EVENT_NAME": "push",
                "GITHUB_REF": "refs/tags/v1.2.3",
                "GITHUB_SHA": "ce332e5",
                "GITHUB_REPOSITORY": "codingXiang/YMB-P-Cut",
                "GITHUB_RUN_ID": "99",
                "WAIT_FOR_APPEAR_SECONDS": "0",
                "POLL_SECONDS": "0",
            })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reuse=true", result.stdout)
        self.assertIn("run_id=49763061293", result.stdout)

    def test_failed_windows_pc_run_falls_back_to_building(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _fake_gh(root)
            listing = root / "list.json"
            listing.write_text(
                '{"workflow_runs":[{"id":7,"status":"completed","conclusion":"failure",'
                '"head_sha":"abc","event":"push","head_branch":"windows-pc",'
                '"created_at":"2026-12-16T09:00:00Z"}]}',
                encoding="utf-8",
            )
            result = _run({
                "PATH": f"{root}:{os.environ['PATH']}",
                "GH_FIXTURE_LIST": str(listing),
                "GH_FIXTURE_RUN": str(listing),
                "GITHUB_EVENT_NAME": "push",
                "GITHUB_REF": "refs/tags/v1.2.3",
                "GITHUB_SHA": "abc",
                "GITHUB_REPOSITORY": "codingXiang/YMB-P-Cut",
                "WAIT_FOR_APPEAR_SECONDS": "0",
                "POLL_SECONDS": "0",
            })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reuse=false", result.stdout)

    def test_in_progress_run_is_waited_on_until_success(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _fake_gh(root)
            listing = root / "list.json"
            listing.write_text(
                '{"workflow_runs":[{"id":21,"status":"in_progress","conclusion":null,'
                '"head_sha":"abc","event":"push","head_branch":"windows-pc",'
                '"created_at":"2026-12-16T09:00:00Z"}]}',
                encoding="utf-8",
            )
            later = root / "run.json"
            later.write_text(
                '{"id":21,"status":"completed","conclusion":"success","head_sha":"abc",'
                '"event":"push","head_branch":"windows-pc"}',
                encoding="utf-8",
            )
            result = _run({
                "PATH": f"{root}:{os.environ['PATH']}",
                "GH_FIXTURE_LIST": str(listing),
                "GH_FIXTURE_RUN": str(later),
                "GITHUB_EVENT_NAME": "push",
                "GITHUB_REF": "refs/tags/v1.2.3",
                "GITHUB_SHA": "abc",
                "GITHUB_REPOSITORY": "codingXiang/YMB-P-Cut",
                "WAIT_FOR_APPEAR_SECONDS": "5",
                "POLL_SECONDS": "0",
                "MAX_WAIT_SECONDS": "30",
            })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reuse=true", result.stdout)
        self.assertIn("run_id=21", result.stdout)

    def test_missing_windows_pc_run_falls_back_immediately(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _fake_gh(root)
            listing = root / "list.json"
            listing.write_text('{"workflow_runs":[]}', encoding="utf-8")
            result = _run({
                "PATH": f"{root}:{os.environ['PATH']}",
                "GH_FIXTURE_LIST": str(listing),
                "GH_FIXTURE_RUN": str(listing),
                "GITHUB_EVENT_NAME": "push",
                "GITHUB_REF": "refs/tags/v1.2.3",
                "GITHUB_SHA": "abc",
                "GITHUB_REPOSITORY": "codingXiang/YMB-P-Cut",
                "WAIT_FOR_APPEAR_SECONDS": "0",
                "POLL_SECONDS": "1",
            })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reuse=false", result.stdout)
        self.assertIn("no windows-pc push run", result.stderr)


if __name__ == "__main__":
    unittest.main()
