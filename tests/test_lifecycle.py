"""Exercise install/update/restore through the CLI using two local Windows app fixtures."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import localize
from discovery import IDE_PRELOAD
from test_archive import fixture as write_archive
from test_windows_bundle import DISABLED, exe_image


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.base = self.root / "日本語版のコピー"
        sources = self.root / "元のアプリ"
        self.desktop = sources / "Antigravity"
        self.ide = sources / "Antigravity IDE"
        self.asar = self.desktop / "resources/app.asar"
        self.asar.parent.mkdir(parents=True)
        write_archive(self.asar)
        (self.desktop / "Antigravity.exe").write_bytes(exe_image(DISABLED))
        app = self.ide / "resources/app"
        self.preload = app / IDE_PRELOAD
        self.preload.parent.mkdir(parents=True)
        self.preload.write_bytes(b"/* IDE v1 */")
        (app / "product.json").write_text('{"applicationName":"antigravity-ide"}', encoding="utf-8")
        (self.ide / "Antigravity IDE.exe").write_bytes(b"fixture IDE")
        for mocked in (patch.object(sys, "platform", "win32"),
                       patch.object(localize, "library", return_value=self.base),
                       patch.object(localize, "check_closed")):
            mocked.start()
            self.addCleanup(mocked.stop)

    def cli(self, *args):
        with patch.object(sys, "argv", ["localize.py", *map(str, args)]), redirect_stdout(StringIO()):
            self.assertEqual(localize.main(), 0)

    def install_both(self):
        self.cli("install", "--app", self.desktop, "--app", self.ide)

    def copies(self):
        return (self.base / "desktop" / self.desktop.name / self.asar.relative_to(self.desktop),
                self.base / "ide" / self.ide.name / self.preload.relative_to(self.ide))

    def test_both_apps_update_launch_and_restore(self):
        original_asar = self.asar.read_bytes()
        self.install_both()
        archive, preload = self.copies()
        self.assertNotEqual(archive.read_bytes(), original_asar)
        self.assertEqual(self.asar.read_bytes(), original_asar)
        first = preload.read_bytes()
        self.assertTrue(first.startswith(self.preload.read_bytes()))
        self.assertGreater(len(first), len(self.preload.read_bytes()))
        self.install_both()
        self.assertEqual(first, preload.read_bytes())
        self.preload.write_bytes(b"/* IDE v2 */")
        self.install_both()
        self.assertEqual(preload.read_bytes(), first.replace(b"/* IDE v1 */", b"/* IDE v2 */", 1))
        with patch.object(localize.subprocess, "Popen") as start:
            self.cli("open", "--target", "ide")
            localized = self.base / "ide" / self.ide.name
            start.assert_called_once_with([str(localized / "Antigravity IDE.exe"), "--locale=ja"], cwd=localized)
        self.cli("restore", "--target", "ide")
        self.assertFalse(preload.exists())
        self.assertTrue(archive.is_file())
        self.cli("restore")
        self.cli("restore")  # already restored
        self.assertFalse(archive.exists())
        self.assertEqual(self.asar.read_bytes(), original_asar)
        self.assertEqual(self.preload.read_bytes(), b"/* IDE v2 */")

    def test_failed_prepare_or_publish_keeps_both_previous_copies(self):
        self.install_both()
        archive, preload = self.copies()
        before = archive.read_bytes(), preload.read_bytes()
        self.preload.write_bytes(b"/* IDE v2 */")
        with patch("localize.update_ide_checksum", side_effect=ValueError("unsupported build")):
            with self.assertRaisesRegex(ValueError, "unsupported"):
                self.install_both()
        self.assertEqual(before, (archive.read_bytes(), preload.read_bytes()))
        original_rename = Path.rename

        def interrupt_second_publish(folder, dest):
            if (folder.name == "ide" and folder.parent.name.startswith(".build-")
                    and dest == self.base / "ide"):
                raise PermissionError("file in use")
            return original_rename(folder, dest)

        with patch.object(Path, "rename", interrupt_second_publish):
            with self.assertRaises(PermissionError):
                self.install_both()
        self.assertEqual(before, (archive.read_bytes(), preload.read_bytes()))
        self.assertEqual({path.name for path in self.base.iterdir()}, {".install.lock", "desktop", "ide"})

    def test_unknown_directories_and_duplicate_targets_are_preserved(self):
        duplicate = self.root / "IDE again"
        shutil.copytree(self.ide, duplicate)
        with self.assertRaises(ValueError):
            self.cli("install", "--app", self.ide, "--app", duplicate)
        self.assertFalse((self.base / "ide").exists())
        self.install_both()
        archive, _ = self.copies()
        saved = (self.base / "ide/日本語版.json").read_bytes()
        (self.base / "ide/日本語版.json").unlink()
        notes = self.base / "ide/自分のノート.txt"
        notes.write_text("保存する", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.cli("restore")
        self.assertTrue(archive.exists())
        self.assertEqual(notes.read_text(encoding="utf-8"), "保存する")
        with self.assertRaises(ValueError):
            self.install_both()
        (self.base / "ide/日本語版.json").write_bytes(saved)
        with self.assertRaises(ValueError):
            self.cli("restore")
        self.assertTrue(archive.exists())
        self.assertEqual(notes.read_text(encoding="utf-8"), "保存する")
        notes.unlink()
        unrelated = self.base / "別フォルダー"
        unrelated.mkdir()
        self.cli("restore")
        self.assertTrue(unrelated.is_dir())

    def test_reopen_after_interrupted_swap_restores_previous_copy(self):
        self.install_both()
        destination = self.base / "ide"
        previous = self.base / "ide.previous"
        destination.rename(previous)
        with patch.object(localize.subprocess, "Popen") as start:
            self.cli("open", "--target", "ide")
            localized = destination / self.ide.name
            start.assert_called_once_with([str(localized / "Antigravity IDE.exe"), "--locale=ja"], cwd=localized)
        self.assertFalse(previous.exists())

    def test_managed_copy_cannot_become_its_own_source(self):
        self.install_both()
        _, preload = self.copies()
        before = preload.read_bytes()
        with self.assertRaises(ValueError):
            self.cli("install", "--app", self.base / "ide" / self.ide.name)
        self.assertEqual(preload.read_bytes(), before)
        manifest = json.loads((self.base / "ide/日本語版.json").read_bytes())
        self.assertEqual(Path(manifest["source"]), self.ide)
