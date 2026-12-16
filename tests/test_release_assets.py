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
            self.assertIn("Download-GPU-YMB-P-Cut.bat", result["files"])
            notes = (out / "RELEASE-NOTES.md").read_text(encoding="utf-8")
            self.assertNotIn("oras", notes.casefold())
            self.assertIn("Download-GPU-YMB-P-Cut.bat", notes)
            self.assertIn("下載並組合 GPU 版", notes)
            self.assertIn("啟動 YMB P-Cut.vbs", notes)
            guide = (ROOT / "packaging" / "README.html").read_text(encoding="utf-8")
            self.assertIn(
                "https://github.com/codingXiang/YMB-P-Cut/releases/latest/download/YMB-P-Cut-Portable-windows-x64.zip",
                guide,
            )
            self.assertIn(
                "https://github.com/codingXiang/YMB-P-Cut/releases/latest/download/Download-GPU-YMB-P-Cut.bat",
                guide,
            )
            self.assertIn("仍要執行", guide)
            self.assertNotIn("再解壓一次", guide)
            self.assertIn("README.html", result["files"])
            self.assertIn("README.html", notes)
            self.assertIn("YMB-P-Cut-Portable-GPU", notes)
            bat = (out / "Download-GPU-YMB-P-Cut.bat").read_bytes()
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

    def test_only_version_tags_publish_a_release(self) -> None:
        text = (ROOT / ".github" / "workflows" / "portable-windows.yml").read_text(encoding="utf-8")
        self.assertEqual(text.count("actions/upload-artifact@v4"), 2)
        self.assertNotIn("packages:", text)
        self.assertNotIn("ghcr", text.casefold())
        self.assertNotIn("oras", text.casefold())
        self.assertNotIn("windows-pc-latest", text)
        self.assertEqual(text.count("contents: write"), 1)
        self.assertIn("cancel-in-progress: ${{ github.ref_type != 'tag' }}", text)
        self.assertIn("run-id: ${{ needs.find-prior-build.outputs.run_id }}", text)
        release = text.split("github-release:", 1)[1]
        self.assertIn("contents: write", release)
        self.assertIn("runs-on: ubuntu-latest", release)
        self.assertNotIn("windows-latest", release)
        self.assertIn("startsWith(github.ref, 'refs/tags/v')", release)
        self.assertIn("needs.find-prior-build.outputs.reuse == 'true'", release)
        self.assertIn("if: github.event_name != 'pull_request'", text)
        self.assertIn("github.event_name == 'pull_request'", text)
        self.assertEqual(text.count("github.event_name != 'pull_request'"), 3)
        self.assertIn("Download-GPU-YMB-P-Cut.bat", release)
        self.assertEqual(text.count("cscript.exe //nologo"), 2)
        self.assertEqual(text.count("assert_readme_zip.ps1"), 2)
        self.assertIn("-Folder YMB-P-Cut-Portable-GPU", text)
        self.assertIn("-Folder YMB-P-Cut-Portable", text)
        self.assertIn("YMB_PCUT_VBS_CHECK", text)
        self.assertFalse((ROOT / "packaging" / "publish_ghcr.sh").exists())
        for name in ("免安裝版說明.md", "README-WINDOWS.md", "README.md"):
            doc = (ROOT / name).read_text(encoding="utf-8")
            self.assertNotIn("oras", doc.casefold(), name)
            self.assertNotIn("ghcr", doc.casefold(), name)
            self.assertNotIn("windows-pc-latest", doc, name)


if __name__ == "__main__":
    unittest.main()
