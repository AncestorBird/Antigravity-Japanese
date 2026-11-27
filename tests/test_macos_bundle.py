import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import macos_bundle as mac


class MacBundleTests(unittest.TestCase):
    def test_helper_and_library_are_signed_before_their_parent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve() / "Antigravity IDE.app"
            helper = root / "Contents/Frameworks/Antigravity IDE Helper.app"
            for bundle in (root, helper):
                contents = bundle / "Contents"
                (contents / "MacOS").mkdir(parents=True)
                # The real IDE helpers use the implicit executable name.
                (contents / "Info.plist").write_bytes(plistlib.dumps({"CFBundleName": bundle.stem}))
                exe = contents / "MacOS" / bundle.stem
                exe.write_bytes(bytes.fromhex("cffaedfe"))
                exe.chmod(0o755)
            library = helper / "Contents/Frameworks/libexample.dylib"
            library.parent.mkdir()
            library.write_bytes(bytes.fromhex("cffaedfe"))
            self.assertEqual(mac._code_objects(root), [library, helper, root])
            other = root.parent / "outside"
            os.link(library, other)
            with self.assertRaises(ValueError):
                mac._code_objects(root)

    def test_requires_unambiguous_valid_keychain_identity(self):
        key1, key2 = "A" * 40, "B" * 40
        listing = (f'  1) {key1} "Apple Development: Example (ABC123)"\n'
                   f'  2) {key2} "Developer ID Application: Example (TEAMABC123)"\n'
                   f'  3) {"C"*40} "Developer ID Installer: Example (TEAMABC123)"\n').encode()
        command = subprocess.CompletedProcess([], 0, listing, b"")
        with patch.object(mac, "_run", return_value=command), patch.dict(os.environ, clear=True):
            with self.assertRaises(ValueError):
                mac.signing_identity()
            os.environ["AG_JAPANESE_SIGN_IDENTITY"] = key2.lower()
            self.assertEqual(mac.signing_identity(), key2)

    def test_reads_xml_entitlements_and_runtime_flags(self):
        entitlements = {"com.apple.security.cs.allow-jit": True}
        output = subprocess.CompletedProcess([], 0, plistlib.dumps(entitlements),
            b"CodeDirectory v=20500 size=490 flags=0x10000(runtime)\nTeamIdentifier=TEAMABC123\n")
        with patch.object(mac, "_run", return_value=output) as run:
            self.assertEqual(mac._profile(Path("Example.app")), (entitlements, True, "TEAMABC123"))
            self.assertIn("--xml", run.call_args.args[0])
