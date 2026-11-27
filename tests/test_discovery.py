import json
import tempfile
import unittest
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import patch

from discovery import IDE_PRELOAD, Target, check_closed, discover


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()

    def ide(self, resources, product):
        app = resources / "app"
        preload = app / IDE_PRELOAD
        preload.parent.mkdir(parents=True)
        preload.write_text("// preload", encoding="utf-8")
        (app / "product.json").write_text(json.dumps(product), encoding="utf-8")
        return preload

    def test_ide_both_names_including_renamed_bundle(self):
        for name in ("antigravity", "antigravity-ide"):
            root = self.folder / (name + "-custom.app")
            preload = self.ide(root / "Contents/Resources", {"applicationName": name})
            self.assertEqual(discover([root, root]), [Target("ide", root, preload)])

    def test_unrelated_and_unsupported_installs(self):
        root = self.folder / "Antigravity"
        self.ide(root / "resources", {"nameShort": "Antigravity Experiment"})
        with self.assertRaises(ValueError):
            discover([root])
        with patch("discovery._default_roots", return_value=[root]):
            self.assertEqual(discover([]), [])

    def test_windows_versioned_ide(self):
        root = self.folder / "Antigravity IDE"
        first = root / "a1b2c3d4e5"
        product = {"applicationName": "antigravity-ide"}
        preload = self.ide(first / "resources", product)
        (root / "Antigravity IDE.exe").touch()
        self.assertEqual(discover([root]), [Target("ide", root, preload)])
        self.ide(root / "1020304050" / "resources", product)
        with self.assertRaisesRegex(ValueError, "複数"):
            discover([root])
        self.assertEqual(discover([first]), [Target("ide", root, preload)])
        (root / "bin").mkdir()
        (root / "bin/antigravity-ide.cmd").write_text(
            r'"%~dp0..\a1b2c3d4e5\resources\app\out\cli.js"', encoding="ascii")
        self.assertEqual(discover([root]), [Target("ide", root, preload)])

    def test_desktop_requires_verified_archive(self):
        root = self.folder / "Hub"
        archive = root / "Contents/Resources/app.asar"
        archive.parent.mkdir(parents=True)
        archive.write_bytes(b"placeholder")
        with patch("discovery.desktop_recognized", return_value=True) as recognize:
            self.assertEqual(discover([root]), [Target("desktop", root, archive)])
        recognize.assert_called_once_with(archive)
        with self.assertRaises(ValueError):
            discover([root])

    def test_process_check_disambiguates_two_installs(self):
        current = self.folder / "Antigravity.app"
        other = self.folder / "Antigravity IDE.app"
        launched = other / "Contents/MacOS/Electron"
        target = Target("desktop", current, current / "Contents/Resources/app.asar")
        with patch("discovery.sys.platform", "darwin"), patch("discovery.subprocess.run") as run:
            run.return_value = CompletedProcess([], 0, stdout=str(launched))
            check_closed(target)
            run.return_value = CompletedProcess([], 0, stdout=str(current / "Contents/MacOS/Antigravity"))
            with self.assertRaisesRegex(RuntimeError, "終了"):
                check_closed(target)
