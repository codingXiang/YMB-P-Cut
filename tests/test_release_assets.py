"""Release parts rejoin to the original zip, and publishing stays off pull requests."""
from __future__ import annotations

import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "prepare_release_assets", ROOT / "packaging" / "prepare_release_assets.py",
)
prepare_release_assets = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(prepare_release_assets)
prepare_release_dir = prepare_release_assets.prepare_release_dir
rejoin_files = prepare_release_assets.rejoin_files
sha256_file = prepare_release_assets.sha256_file


class ReleaseAssetTests(unittest.TestCase):
    def test_small_zip_stays_whole_and_large_zip_rejoins(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cpu = root / "YMB-P-Cut-Portable-windows-x64.zip"
            gpu = root / "YMB-P-Cut-Portable-windows-x64-gpu.zip"
            cpu.write_bytes(b"cpu-bytes")
            gpu.write_bytes(b"x" * 100)
            out = root / "release"
            result = prepare_release_dir(
                cpu, gpu, out, version="v0.0.0-test", asset_limit=100, part_size=40,
            )
            self.assertFalse(result["cpu_split"])
            self.assertTrue(result["gpu_split"])
            self.assertEqual(sha256_file(out / cpu.name), hashlib.sha256(b"cpu-bytes").hexdigest())
            parts = sorted(out.glob(gpu.name + ".*"))
            self.assertEqual([path.name for path in parts], [
                f"{gpu.name}.001", f"{gpu.name}.002", f"{gpu.name}.003",
            ])
            self.assertTrue(all(path.stat().st_size <= 40 for path in parts))
            rejoined = root / "rejoined.zip"
            rejoin_files(parts, rejoined)
            self.assertEqual(rejoined.read_bytes(), gpu.read_bytes())
            sums = (out / "SHA256SUMS.txt").read_text(encoding="utf-8")
            self.assertIn(f"{sha256_file(gpu)}  {gpu.name}", sums)
            self.assertIn("rejoin-gpu-zip.bat", result["files"])
            self.assertIn("下載並組合GPU版.bat", result["files"])
            notes = (out / "RELEASE-NOTES.md").read_text(encoding="utf-8")
            self.assertNotIn("oras", notes.casefold())
            self.assertIn("下載並組合GPU版.bat", notes)
            self.assertIn("啟動 YMB P-Cut.vbs", notes)
            bat = (out / "下載並組合GPU版.bat").read_bytes()
            bat.decode("ascii")
            text = bat.decode("ascii")
            self.assertIn("releases/download/v0.0.0-test/YMB-P-Cut-Portable-windows-x64-gpu.zip.001", text)
            self.assertIn(sha256_file(gpu), text)
            decoded = []
            for block in text.split("Say @(")[1:]:
                numbers = block.split(")", 1)[0]
                decoded.append("".join(chr(int(item)) for item in numbers.split(",") if item))
            self.assertIn("請用瀏覽器登入 GitHub", "".join(decoded))

    def test_rejoin_scripts_use_binary_concat(self) -> None:
        bat = (ROOT / "packaging" / "rejoin-gpu-zip.bat").read_text(encoding="utf-8")
        ps1 = (ROOT / "packaging" / "rejoin-gpu-zip.ps1").read_text(encoding="utf-8")
        self.assertIn("copy /b !LIST! \"%OUT%\" /b", bat)
        self.assertIn("CopyTo", ps1)
        self.assertIn("SHA256SUMS.txt", ps1)

    def test_workflow_publishes_only_branch_and_tag_pushes(self) -> None:
        text = (ROOT / ".github" / "workflows" / "portable-windows.yml").read_text(encoding="utf-8")
        self.assertEqual(text.count("actions/upload-artifact@v4"), 2)
        publish = text.split("publish-packages:", 1)[1].split("github-release:", 1)[0]
        release = text.split("github-release:", 1)[1]
        self.assertIn("packages: write", publish)
        self.assertNotIn("contents: write", publish)
        self.assertIn("github.event_name == 'push'", publish)
        self.assertIn("refs/heads/windows-pc", publish)
        self.assertNotIn("pull_request", publish)
        self.assertIn("contents: write", release)
        self.assertNotIn("packages:", release)
        self.assertIn("rejoin-gpu-zip.bat", release)
        self.assertIn("windows-pc-latest", release)
        self.assertIn("--prerelease", release)
        self.assertNotIn("if ($tag -match '-')", release)
        script = (ROOT / "packaging" / "publish_ghcr.sh").read_text(encoding="utf-8")
        self.assertIn("Refusing to publish", script)
        user_doc = (ROOT / "免安裝版說明.md").read_text(encoding="utf-8")
        self.assertNotIn("oras", user_doc.casefold())
        maintainer = (ROOT / "README-WINDOWS.md").read_text(encoding="utf-8")
        self.assertIn("維護人員", maintainer)
        self.assertIn("oras pull", maintainer)

    def test_publish_tags_skip_latest_for_prerelease(self) -> None:
        import os
        import subprocess
        script = ROOT / "packaging" / "publish_ghcr.sh"
        cases = {
            ("refs/tags/v0.0.0-test", "v0.0.0-test"): "abcdef1,v0.0.0-test",
            ("refs/tags/v1.2.3", "v1.2.3"): "abcdef1,v1.2.3,latest",
            ("refs/heads/windows-pc", "windows-pc"): "abcdef1,windows-pc,latest",
        }
        for (ref, name), expected in cases.items():
            env = os.environ.copy()
            env.update({
                "GH_SHA": "abcdef1234567890",
                "GH_REF": ref,
                "GH_REF_NAME": name,
                "GH_REPO": "codingXiang/YMB-P-Cut",
            })
            result = subprocess.run(
                ["bash", str(script), "--print-tags"], capture_output=True, text=True, env=env, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), expected)
        env = os.environ.copy()
        env.update({
            "GH_SHA": "abcdef1234567890",
            "GH_REF": "refs/pull/1/merge",
            "GH_REF_NAME": "1",
            "GH_REPO": "codingXiang/YMB-P-Cut",
        })
        refused = subprocess.run(
            ["bash", str(script), "--print-tags"], capture_output=True, text=True, env=env, check=False,
        )
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Refusing to publish", refused.stderr)


if __name__ == "__main__":
    unittest.main()
