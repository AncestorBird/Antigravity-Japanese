"""Seal a private Japanese app copy using a macOS keychain signing identity."""

from __future__ import annotations

import os
import plistlib
import re
import subprocess
import sys
from pathlib import Path

from archive_patch import asar_header_digest

CODESIGN = "/usr/bin/codesign"
SECURITY = "/usr/bin/security"
MACHO = {
    bytes.fromhex(value) for value in
    ("feedface", "cefaedfe", "feedfacf", "cffaedfe", "cafebabe", "bebafeca", "cafebabf", "bfbafeca")
}
BUNDLES = {".app", ".framework", ".xpc", ".appex", ".bundle", ".plugin"}


def _run(arguments: list[str]) -> subprocess.CompletedProcess:
    result = subprocess.run(arguments, capture_output=True, timeout=180)
    if result.returncode:
        message = (result.stderr or result.stdout).decode("utf-8", "replace").strip()
        raise ValueError(f"macOS の署名処理に失敗しました。{message}")
    return result


def signing_identity() -> str:
    listing = _run([SECURITY, "find-identity", "-v", "-p", "codesigning"]).stdout.decode("utf-8", "replace")
    found = re.findall(r'^\s*\d+\) ([0-9a-fA-F]{40}) "((?:Apple Development|Developer ID Application): [^"]+)"\s*$', listing, re.M)
    requested = os.environ.get("AG_JAPANESE_SIGN_IDENTITY", "").strip()
    if requested:
        found = [(digest, name) for digest, name in found
                 if requested.upper() == digest.upper() or requested == name]
    if len(found) == 1:
        return found[0][0]
    if not found:
        raise ValueError("macOS 日本語版コピーに署名できる証明書が見つかりません。"
                         "Xcode の Accounts → Manage Certificates で Apple Development 証明書を作成するか、"
                         "有効な Developer ID Application 証明書を選択してください。")
    raise ValueError("署名用証明書が複数あります。使用する証明書の SHA-1 を "
                     "AG_JAPANESE_SIGN_IDENTITY に指定してください。\n"
                     + "\n".join(f"{digest}  {name}" for digest, name in found))


def _bundle_binary(bundle: Path) -> Path | None:
    if bundle.suffix == ".framework":
        plist = bundle / "Resources/Info.plist"
        directory = bundle
    else:
        plist = bundle / "Contents/Info.plist"
        directory = bundle / "Contents/MacOS"
    if not plist.is_file():
        return None
    info = plistlib.loads(plist.read_bytes())
    name = info.get("CFBundleExecutable")
    # CoreFoundation also resolves apps that use the bundle name as their executable.
    if name is None and (directory / bundle.stem).is_file():
        name = bundle.stem
    if not isinstance(name, str) or not name or Path(name).name != name:
        return None
    binary = (directory / name).resolve()
    if not binary.is_relative_to(bundle) or not binary.is_file():
        raise ValueError(f"署名対象の実行ファイルを確認できません。{bundle}")
    return binary


def _code_objects(root: Path) -> list[Path]:
    """Sign nested libraries first. Keep independently launched vendor tools in Resources signed."""
    bundles, bundle_mains, binaries = set(), set(), set()
    frameworks = root / "Contents/Frameworks"
    for directory, _, names in os.walk(root):
        location = Path(directory)
        if location.suffix.lower() in BUNDLES:
            main = _bundle_binary(location)
            if main is not None:
                bundles.add(location)
                bundle_mains.add(main)
        for name in names:
            path = location / name
            if path.is_symlink():
                continue
            # codesign may rewrite executables and CodeResources. Protect the source
            # when a caller accidentally provided a hard-linked copy instead of a clone.
            if path.stat().st_nlink > 1:
                raise ValueError(f"独立したアプリコピーが必要です。ハードリンクが見つかりました。{path}")
            if not (path.suffix in (".dylib", ".so", ".node") or
                    (path.is_relative_to(frameworks) and os.access(path, os.X_OK))):
                continue
            with path.open("rb") as stream:
                if stream.read(4) in MACHO:
                    binaries.add(path)
    if root not in bundles:
        raise ValueError(f"macOS アプリの実行ファイルを確認できません。{root}")
    return sorted((binaries - bundle_mains) | bundles, key=lambda p: (-len(p.parts), str(p)))


def _update_integrity(target, root: Path) -> None:
    if target.kind != "desktop":
        return
    plist_path = root / "Contents/Info.plist"
    original = plist_path.read_bytes()
    info = plistlib.loads(original)
    table = info.get("ElectronAsarIntegrity", {})
    if not isinstance(table, dict):
        raise ValueError("ElectronAsarIntegrity の形式を確認できません。")
    record = table.get("Resources/app.asar")
    if record is None:
        return
    if (not isinstance(record, dict) or record.get("algorithm") != "SHA256" or
            record.get("hash") != asar_header_digest(target.resource)):
        raise ValueError("公式アプリの ASAR と Info.plist の整合性を確認できません。")
    record["hash"] = asar_header_digest(root / target.resource.relative_to(target.root))
    fmt = plistlib.FMT_BINARY if original.startswith(b"bplist") else plistlib.FMT_XML
    plist_path.write_bytes(plistlib.dumps(info, fmt=fmt, sort_keys=False))


def _profile(obj: Path) -> tuple[dict, bool, str]:
    details = _run([CODESIGN, "--display", "--verbose=4", "--entitlements", "-", "--xml", str(obj)])
    entitlements = plistlib.loads(details.stdout) if details.stdout.strip() else {}
    info = details.stderr.decode("utf-8", "replace")
    flags = re.search(r"(?m)^CodeDirectory .*?flags=0x([0-9a-fA-F]+)", info)
    team = re.search(r"(?m)^TeamIdentifier=(.*)$", info)
    if flags is None or not isinstance(entitlements, dict):
        raise ValueError(f"署名の実行時保護を確認できません。{obj}")
    return entitlements, bool(int(flags.group(1), 16) & 0x10000), team[1].strip() if team else ""


def finalize(target, staged_root: Path) -> None:
    if sys.platform != "darwin":
        raise ValueError("macOS のアプリ署名には macOS が必要です。")
    root = staged_root.resolve()
    source = target.root.resolve()
    if source == root or root.is_relative_to(source) or source.is_relative_to(root):
        raise ValueError("公式アプリと別の場所に日本語版のコピーを用意してください。")
    identity = signing_identity()
    # Verify Google's original, then only sign the independently staged files.
    _run([CODESIGN, "--verify", "--strict", "--deep", str(source)])
    _run([CODESIGN, "--verify", "-R=anchor apple generic and certificate leaf[subject.OU] = \"EQHXZ8M8AV1\"", str(source)])
    objects = _code_objects(root)
    profiles = {obj: _profile(source / obj.relative_to(root)) for obj in objects}
    for obj, (entitlements, _, _) in profiles.items():
        if any(key.endswith(("application-identifier", "team-identifier", "keychain-access-groups"))
               for key in entitlements):
            raise ValueError(f"開発チームに紐づくアクセス権を保持できないため、この版は署名できません。{obj}")
    _update_integrity(target, root)
    # Each signed helper keeps its own entitlements and hardened runtime settings.
    # Let codesign generate the designated requirement for the new signing team.
    for obj in objects:
        _run([CODESIGN, "--force", "--sign", identity, "--timestamp=none",
              "--preserve-metadata=identifier,entitlements,flags,runtime", str(obj)])
    _run([CODESIGN, "--verify", "--deep", "--strict", str(root)])
    local_team = _profile(root)[2]
    if not re.fullmatch(r"[A-Z0-9]{10}", local_team):
        raise ValueError("ローカル署名の開発チーム ID を確認できません。")
    for obj, original in profiles.items():
        if _profile(obj) != (original[0], original[1], local_team):
            raise ValueError(f"署名後のアクセス権・実行時保護・開発チームを確認できません。{obj}")
