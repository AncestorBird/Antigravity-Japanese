"""Install the Japanese workbench language pack with the target IDE's bundled CLI."""

import os
import plistlib
import subprocess
from pathlib import Path

from discovery import IDE_PRELOAD, Target

LANGUAGE_PACK_ID = "MS-CEINTL.vscode-language-pack-ja"


def _bundled_cli(target: Target):
    if target.kind != "ide" or target.resource.parts[-len(IDE_PRELOAD.parts):] != IDE_PRELOAD.parts:
        raise ValueError("日本語言語パックの対象は Antigravity IDE です。")
    root = target.root.resolve(strict=True)
    app = target.resource.parents[len(IDE_PRELOAD.parts) - 1]
    if app == root / "Contents" / "Resources" / "app":
        with (root / "Contents" / "Info.plist").open("rb") as stream:
            name = plistlib.load(stream).get("CFBundleExecutable")
        if not isinstance(name, str) or Path(name).name != name or not name:
            raise ValueError("アプリの Info.plist から実行ファイルを特定できません。")
        executable = root / "Contents" / "MacOS" / name
    else:
        names = ("Antigravity IDE.exe", "Antigravity.exe")
        executable = next((root / name for name in names if (root / name).is_file()), None)
        if executable is None:
            raise FileNotFoundError(f"Antigravity IDE の実行ファイルが見つかりません: {root}")

    launcher = app / "out" / "cli.js"
    for path in (executable, launcher):
        if not path.is_file() or root not in path.resolve().parents:
            raise ValueError(f"対象 IDE に同梱のファイルを確認できません: {path}")
    return [str(executable), str(launcher)]


def ensure_language_pack(target: Target) -> bool:
    """Return True if installed now, or False if the IDE already had the pack."""
    command = _bundled_cli(target)
    env = os.environ.copy()
    for name in ("VSCODE_DEV", "VSCODE_IPC_HOOK_CLI", "NODE_OPTIONS", "NODE_REPL_EXTERNAL_MODULE"):
        env.pop(name, None)
    env["ELECTRON_RUN_AS_NODE"] = "1"

    def run(*flags):
        return subprocess.run(
            command + list(flags), env=env, capture_output=True, timeout=180,
            encoding="utf-8", errors="replace",
        )

    def check_status(result):
        if result.returncode != 0:
            details = (result.stderr or result.stdout).strip()
            raise RuntimeError(f"IDE の拡張機能操作に失敗しました ({result.returncode}): {details}")

    def installed():
        result = run("--list-extensions")
        check_status(result)
        return LANGUAGE_PACK_ID.lower() in (line.strip().lower() for line in result.stdout.splitlines())

    if installed():
        return False
    result = run("--install-extension", LANGUAGE_PACK_ID)
    # Some builds exit abnormally during CLI teardown after registering the pack.
    if not installed():
        check_status(result)
        raise RuntimeError("IDE の拡張機能一覧に日本語言語パックが見つかりません。")
    return True
