import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path

from archive_patch import asar_header_digest, desktop_payload, desktop_recognized


def digest(data):
    return hashlib.sha256(data).hexdigest()


# Write the same two Chromium pickles as Electron's ASAR format. Use
# noncanonical JSON spacing and non-ASCII metadata to exercise byte lengths.
def fixture(path, product="Antigravity", damaged=False):
    package = json.dumps({
        "name": "antigravity", "productName": product, "main": "dist/main.js"
    }).encode()
    original = b"/* original */"
    main = b"// startup"
    files = {"files": {
        "package.json": {"size": len(package), "offset": "0"},
        "dist": {"files": {
            "preload.js": {
                "size": len(original),
                "offset": str(len(package)),
                "integrity": {
                    "algorithm": "SHA256",
                    "hash": digest(original) if not damaged else "0" * 64,
                    "blockSize": 8,
                    "blocks": [digest(original[i:i+8]) for i in range(0, len(original), 8)],
                }
            },
            "main.js": {"size": len(main), "offset": str(len(package + original)), "executable": True},
        }},
        "リンク": {"link": "dist/main.js"},
        "native.node": {"size": 123456, "unpacked": True},
    }}
    raw = json.dumps(files, indent=1, ensure_ascii=False).encode()
    payload = b"".join([package, original, main])
    header_pickle = (struct.pack("<I", len(raw)) + raw).ljust((4 + len(raw) + 3) & ~3, b"\0")
    header_buf = struct.pack("<I", len(header_pickle)) + header_pickle
    path.write_bytes(struct.pack("<II", 4, len(header_buf)) + header_buf + payload)
    return files, raw, payload


class TestArchive(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "app.asar"

    def test_patch_one_file_and_preserve_metadata(self):
        before, raw, old_payload = fixture(self.path)
        self.assertTrue(desktop_recognized(self.path))
        self.assertEqual(asar_header_digest(self.path), digest(raw))
        original_file = self.path.read_bytes()

        result = desktop_payload(self.path, b"console.log('ok')")
        magic, header_size, pickle_size, length = struct.unpack_from("<4I", result)
        self.assertEqual(magic, 4)
        self.assertEqual(header_size - 4, pickle_size)
        entries = json.loads(result[16:16 + length])
        payload = result[8 + header_size:]
        self.assertEqual(payload[:len(old_payload)], old_payload)
        preload = entries["files"]["dist"]["files"].pop("preload.js")
        before["files"]["dist"]["files"].pop("preload.js")
        self.assertEqual(entries, before)
        start = int(preload["offset"])
        new = payload[start:start + preload["size"]]
        self.assertEqual(new, b"/* original */\nconsole.log('ok')")
        self.assertEqual(preload["integrity"]["hash"], digest(new))
        self.assertEqual(preload["integrity"]["blocks"], [
            digest(new[i:i + 8]) for i in range(0, len(new), 8)
        ])
        self.assertEqual(original_file, self.path.read_bytes())

    def test_wrong_app_and_broken_header(self):
        fixture(self.path, product="Other")
        self.assertFalse(desktop_recognized(self.path))
        with self.assertRaises(ValueError):
            desktop_payload(self.path, b"x")
        self.path.write_bytes(struct.pack("<4I", 4, 12, 8, 2))
        self.assertFalse(desktop_recognized(self.path))
        with self.assertRaises(ValueError):
            desktop_payload(self.path, b"x")

    def test_bad_preload_hash(self):
        fixture(self.path, damaged=True)
        with self.assertRaises(ValueError):
            desktop_payload(self.path, b"x")
