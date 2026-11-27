"""Locate supported Antigravity Desktop and IDE installations."""
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from archive_patch import desktop_recognized


@dataclass(frozen=True)
class Target:
    kind: str
    root: Path
    resource: Path


IDE_PRELOAD = Path("out/vs/base/parts/sandbox/electron-browser/preload.js")
IDE_NAMES = {"antigravity", "antigravity-ide", "antigravity ide"}
VERSION_DIR = re.compile(r"(?:[0-9a-f]{7,40}|app-\d+\.\d+\.\d+(?:[-.][a-z0-9.-]+)?)", re.I | re.ASCII)


def _classify(root: Path, resources: Path):
    archive = resources / "app.asar"
    if archive.is_file() and root in archive.resolve().parents and desktop_recognized(archive):
        return Target("desktop", root, archive)
    app = resources / "app"
    product = app / "product.json"
    preload = app / IDE_PRELOAD
    if not preload.is_file() or root not in preload.resolve().parents or not product.is_file():
        return None
    try:
        data = json.loads(product.read_text(encoding="utf-8-sig"))
    except (UnicodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if any(str(data.get(key, "")).casefold() in IDE_NAMES for key in ("applicationName", "nameShort")):
        return Target("ide", root, preload)
    return None


def _target(path: Path):
    root = path.expanduser().resolve()
    if not root.is_dir():
        return None
    if (root / "Contents" / "Resources").is_dir():
        return _classify(root, root / "Contents" / "Resources")

    # A Windows update can move the resources into a commit-named subdirectory.
    # Also accept an explicitly chosen version directory when two versions coexist.
    if VERSION_DIR.fullmatch(root.name) and (root / "resources").is_dir():
        parent_has_launcher = any((root.parent / name).is_file() for name in
                                  ("Antigravity.exe", "Antigravity IDE.exe"))
        return _classify(root.parent if parent_has_launcher else root, root / "resources")
    direct = _classify(root, root / "resources")
    if direct:
        return direct
    versions = []
    for version in root.iterdir():
        if VERSION_DIR.fullmatch(version.name) and (version / "resources").is_dir():
            match = _classify(root, version / "resources")
            if match:
                versions.append((version, match))
    if len(versions) > 1:
        # Some VS Code-derived Windows installers record the active commit in
        # bin/<product>.cmd. Only use an unambiguous reference to an actual CLI.
        commands = b""
        for name in ("antigravity.cmd", "antigravity-ide.cmd"):
            launcher = root / "bin" / name
            if launcher.is_file():
                commands += launcher.read_bytes().lower().replace(b"/", b"\\") + b"\n"
        active = [pair for pair in versions if
                  (b"\\" + pair[0].name.lower().encode("ascii") + b"\\resources\\app\\out\\cli.js") in commands]
        if len(active) == 1:
            return active[0][1]
        paths = "\n".join(str(v) for v, _ in versions)
        raise ValueError(f"複数のバージョンが見つかりました。使用するバージョンのフォルダーを指定してください。\n{paths}")
    return versions[0][1] if versions else None


def _registry_roots():
    import winreg

    key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    names = re.compile(r"(?:Google )?Antigravity(?: IDE)?(?: \((?:User|System)\))?", re.I)
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                section = winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view)
            except OSError:
                continue
            with section:
                for i in range(winreg.QueryInfoKey(section)[0]):
                    try:
                        with winreg.OpenKey(section, winreg.EnumKey(section, i)) as entry:
                            name = winreg.QueryValueEx(entry, "DisplayName")[0]
                            if not isinstance(name, str) or not names.fullmatch(name):
                                continue
                            try:
                                location = winreg.QueryValueEx(entry, "InstallLocation")[0]
                            except FileNotFoundError:
                                location = ""
                            if isinstance(location, str) and location.strip():
                                yield Path(os.path.expandvars(location.strip('"')))
                            else:
                                icon = winreg.QueryValueEx(entry, "DisplayIcon")[0]
                                if isinstance(icon, str) and icon.strip():
                                    exe = re.sub(r",\s*-?\d+$", "", icon).strip('"')
                                    yield Path(os.path.expandvars(exe)).parent
                    except OSError:
                        continue


def _default_roots():
    if sys.platform == "darwin":
        for directory in (Path("/Applications"), Path.home() / "Applications"):
            for name in ("Antigravity.app", "Antigravity IDE.app"):
                yield directory / name
    elif sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        bases = [local / "Programs"]
        for key in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
            if os.environ.get(key):
                bases.append(Path(os.environ[key]))
        for base in bases:
            for name in ("Antigravity", "Antigravity IDE", "Google Antigravity"):
                yield base / name
        yield from _registry_roots()


def discover(paths: list[Path]) -> list[Target]:
    targets = {}
    for path in dict.fromkeys(paths or _default_roots()):
        target = _target(Path(path))
        if target:
            targets[target.resource] = target
        elif paths:
            raise ValueError(f"対応する Antigravity のインストール先を確認できません。指定先: {path}")
    return list(targets.values())


def check_closed(target: Target) -> None:
    """Check executable paths so similarly named applications and CLI arguments cannot collide."""
    if sys.platform == "darwin":
        command = ["/bin/ps", "-axww", "-o", "comm="]
    elif sys.platform == "win32":
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        command = [
            str(powershell), "-NoProfile", "-NonInteractive", "-Command",
            "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
            "Get-Process -Name 'Antigravity*' -ErrorAction SilentlyContinue | "
            "ForEach-Object { if ($_.Path) { $_.Path } }; exit 0",
        ]
    else:
        return
    try:
        result = subprocess.run(command, capture_output=True, check=True, timeout=15,
                                encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("アプリの起動状態を確認できません。終了を確認して再実行してください。") from exc
    for executable in result.stdout.splitlines():
        process = Path(executable.strip())
        if process.is_absolute() and target.root in process.parents:
            raise RuntimeError(f"このアプリを完全に終了してから再実行してください。{target.root}")
