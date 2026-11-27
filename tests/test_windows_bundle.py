import os
import struct
import tempfile
import unittest
from pathlib import Path

from windows_bundle import check_desktop_integrity


SENTINEL = b"dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX"
DISABLED = SENTINEL + b"\x01\x09101100011"


def exe_image(wire):
    dos = bytearray(64)
    dos[:2] = b"MZ"
    struct.pack_into("<I", dos, 60, 64)
    return dos + b"PE\x00\x00" + wire


class WindowsIntegrityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "Antigravity.exe"

    def test_disabled_is_accepted_without_modifying_executable(self):
        data = exe_image(DISABLED)
        self.path.write_bytes(data)
        check_desktop_integrity(self.path)
        self.assertEqual(self.path.read_bytes(), data)

    def test_enabled_is_rejected(self):
        self.path.write_bytes(exe_image(SENTINEL + b"\x01\x09101110011"))
        with self.assertRaisesRegex(ValueError, "有効"):
            check_desktop_integrity(self.path)

    def test_absent_removed_unknown_and_truncated_wire_are_rejected(self):
        for wire in (b"", SENTINEL, SENTINEL + b"\x01\x09", SENTINEL + b"\x01\x041011",
                     SENTINEL + b"\x02\x09101100011", SENTINEL + b"\x01\x091011r0011",
                     DISABLED + DISABLED):
            with self.subTest(wire=wire):
                self.path.write_bytes(exe_image(wire))
                with self.assertRaises(ValueError):
                    check_desktop_integrity(self.path)

    def test_missing_executable_is_rejected(self):
        with self.assertRaises(ValueError):
            check_desktop_integrity(self.path)

    @unittest.skipUnless(os.environ.get("ANTIGRAVITY_TEST_WINDOWS_EXE"),
                         "Windows 版の公式実行ファイルが未指定")
    def test_official_executable(self):
        check_desktop_integrity(Path(os.environ["ANTIGRAVITY_TEST_WINDOWS_EXE"]))
