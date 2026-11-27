import base64
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from discovery import IDE_PRELOAD, Target
from ide_checksum import update_ide_checksum
from ide_language import LANGUAGE_PACK_ID, ensure_language_pack


class IdeResourceTests(unittest.TestCase):
    def test_checksum_updates_independent_copy_and_rejects_unmatched_original(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / "staged" / "app"
            app.mkdir(parents=True)
            preload = app / IDE_PRELOAD
            key = IDE_PRELOAD.relative_to("out").as_posix()
            old_hash = base64.b64encode(hashlib.sha256(b"old").digest()).decode().rstrip("=")
            raw = json.dumps({"checksums": {key: old_hash}, "other": "unchanged"}).encode()
            original = root / "product.json"
            original.write_bytes(raw)
            os.link(original, app / "product.json")

            update_ide_checksum(preload, b"old", b"new")
            self.assertEqual(original.read_bytes(), raw)
            new_hash = base64.b64encode(hashlib.sha256(b"new").digest()).decode().rstrip("=")
            self.assertEqual((app / "product.json").read_bytes(),
                             raw.replace(old_hash.encode(), new_hash.encode()))
            with self.assertRaises(ValueError):
                update_ide_checksum(preload, b"wrong", b"new")

    def test_install_registration_survives_cli_shutdown_error(self):
        target = Target("ide", Path("/test"), Path("/test/resources/app") / IDE_PRELOAD)
        absent = subprocess.CompletedProcess([], 0, "", "")
        teardown = subprocess.CompletedProcess([], 134, "", "exit after registering")
        present = subprocess.CompletedProcess([], 0, LANGUAGE_PACK_ID.lower() + "\n", "")
        with patch("ide_language._bundled_cli", return_value=["ide", "cli.js"]), \
                patch("ide_language.subprocess.run", side_effect=[absent, teardown, present, present]):
            self.assertTrue(ensure_language_pack(target))
            self.assertFalse(ensure_language_pack(target))


if __name__ == "__main__":
    unittest.main()
