"""Create and manage per-user Japanese copies of Antigravity Desktop and IDE."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from archive_patch import desktop_payload
from discovery import Target, check_closed, discover
from ide_checksum import update_ide_checksum
from ide_language import ensure_language_pack

HERE = Path(__file__).resolve().parent
KINDS = {"desktop": "Antigravity", "ide": "Antigravity IDE"}
MARKER = "Antigravity-Japanese.copy.v1"


def library() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Applications" / "Antigravity 日本語版"
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "Antigravity-Japanese" / "apps"
    raise ValueError("このツールは Windows または macOS で実行してください。")


def translation(kind: str) -> bytes:
    text = (HERE / "runtime/translate.js").read_text(encoding="utf-8")
    bundle = json.loads((HERE / "runtime/ja.json").read_bytes())
    for field, value in (("/*__TARGET__*/", kind), ("/*__DICTIONARY__*/", bundle)):
        if text.count(field) != 1:
            raise ValueError("翻訳ファイルが揃っていません。ZIP をもう一度展開してください。")
        text = text.replace(field, json.dumps(value, ensure_ascii=True, separators=(",", ":")))
    return b"\n" + text.encode("utf-8") + b"\n"


def win_executable(root: Path, kind: str) -> Path:
    names = (KINDS[kind] + ".exe", "Antigravity.exe")
    for name in names:
        path = root / name
        if path.is_file() and path.resolve().parent == root.resolve():
            return path
    raise FileNotFoundError(f"起動ファイルが見つかりません。{root}")


def installed(folder: Path, kind: str) -> Path | None:
    if not folder.exists() and not folder.is_symlink():
        return None
    try:
        manifest = json.loads((folder / "日本語版.json").read_bytes())
        name = manifest["app"]
        source = manifest["source"]
        if (folder.is_symlink() or manifest.get("format") != MARKER or
                manifest.get("kind") != kind or not isinstance(name, str) or
                not isinstance(source, str) or not Path(source).is_absolute() or
                not name or name in (".", "..") or Path(name).name != name):
            raise ValueError
        app = folder / name
        if not app.is_dir() or app.resolve().parent != folder.resolve():
            raise ValueError
        allowed = {name, "日本語版.json", ".DS_Store", "desktop.ini", "Thumbs.db"}
        if any(entry.name not in allowed for entry in folder.iterdir()):
            raise ValueError
        return app
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise ValueError(f"このツールで作成したコピーと確認できないため操作を中止しました。{folder}") from exc


@contextlib.contextmanager
def locked(base: Path):
    """Native locks release automatically if the installer is interrupted."""
    base.mkdir(parents=True, exist_ok=True)
    with (base / ".install.lock").open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt
                if not stream.tell():
                    stream.write(b"0")
                    stream.flush()
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("別の日本語化操作が進行中です。終了後にやり直してください。") from exc
        yield


def recover(base: Path, kind: str) -> None:
    previous = base / (kind + ".previous")
    if installed(previous, kind):
        dest = base / kind
        if installed(dest, kind):
            shutil.rmtree(previous)
        else:
            previous.rename(dest)


def stage_copy(target: Target, folder: Path) -> Path:
    source = target.root
    mac = sys.platform == "darwin"
    if not mac and (source / "data").exists():
        raise ValueError("ユーザーデータを含むポータブル版は対象外です。通常のインストール版を指定してください。")
    if not mac:
        exe = win_executable(source, target.kind)
        if target.kind == "desktop":
            from windows_bundle import check_desktop_integrity
            check_desktop_integrity(exe)
    out = folder / source.name
    print(f"コピーを作成中　{source}", flush=True)
    if mac:
        subprocess.run(["/usr/bin/ditto", str(source), str(out)], check=True)
    else:
        shutil.copytree(source, out, symlinks=True)
    resource = out / target.resource.relative_to(source)
    if resource.resolve() != resource or not resource.is_file():
        raise ValueError(f"コピー内の翻訳対象を確認できません。{resource}")
    suffix = translation(target.kind)
    if target.kind == "ide":
        original = resource.read_bytes()
        translated = original + suffix
        update_ide_checksum(resource, original, translated)
    else:
        translated = desktop_payload(resource, suffix)
    resource.write_bytes(translated)
    if mac:
        from macos_bundle import finalize
        finalize(target, out)
    data = {"format": MARKER, "kind": target.kind, "app": out.name, "source": str(source)}
    (folder / "日本語版.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def install(base: Path, targets: list[Target]) -> None:
    kinds = [target.kind for target in targets]
    if len(set(kinds)) != len(kinds):
        raise ValueError("同じ種類のアプリが複数あります。--app で使用するアプリを指定してください。")
    storage = base.resolve()
    for target in targets:
        source = target.root.resolve()
        if source.is_relative_to(storage) or storage.is_relative_to(source):
            raise ValueError("元のアプリと日本語版の保存先は別の場所にしてください。")
    if sys.platform == "darwin":
        from macos_bundle import signing_identity
        signing_identity()
    with locked(base):
        for target in targets:
            recover(base, target.kind)
            dest = base / target.kind
            old = installed(dest, target.kind)
            if old:
                check_closed(Target(target.kind, old, old))
            check_closed(target)
        # Prepare both before publishing either. A signing or copy error leaves
        # previously installed copies available for use.
        with tempfile.TemporaryDirectory(dir=base, prefix=".build-") as tmp:
            staging = Path(tmp)
            for target in targets:
                folder = staging / target.kind
                folder.mkdir()
                stage_copy(target, folder)
            swapped = []
            try:
                for kind in kinds:
                    dest, previous = base / kind, base / (kind + ".previous")
                    if dest.exists():
                        dest.rename(previous)
                    try:
                        (staging / kind).rename(dest)
                    except OSError:
                        if previous.exists():
                            previous.rename(dest)
                        raise
                    swapped.append(kind)
            except OSError:
                for kind in reversed(swapped):
                    (base / kind).rename(staging / kind)
                    previous = base / (kind + ".previous")
                    if previous.exists():
                        previous.rename(base / kind)
                raise
            for kind in kinds:
                recover(base, kind)
                print(f"日本語版を作成しました　{installed(base / kind, kind)}")


def remove(base: Path, kinds: list[str]) -> None:
    with locked(base):
        for kind in kinds:
            recover(base, kind)
            app = installed(base / kind, kind)
            if app:
                check_closed(Target(kind, app, app))
        for kind in kinds:
            dest = base / kind
            if installed(dest, kind):
                # Detach before cleaning up so interruption cannot leave a
                # partially removed copy marked as launchable.
                with tempfile.TemporaryDirectory(dir=base, prefix=".remove-") as trash:
                    dest.rename(Path(trash) / kind)
                print(f"日本語版のコピーを削除しました　{KINDS[kind]}")
            else:
                print(f"日本語版のコピーはありません　{KINDS[kind]}")


def launch(base: Path, kind: str) -> None:
    with locked(base):
        recover(base, kind)
        app = installed(base / kind, kind)
        if not app:
            raise ValueError(f"先に {KINDS[kind]} の日本語版を作成してください。")
        info = json.loads((base / kind / "日本語版.json").read_bytes())
        original = Path(info["source"])
        check_closed(Target(kind, original, original))
        if sys.platform == "darwin":
            args = ["--args", "--locale=ja"] if kind == "ide" else []
            subprocess.run(["/usr/bin/open", str(app), *args], check=True)
        else:
            args = ["--locale=ja"] if kind == "ide" else []
            subprocess.Popen([str(win_executable(app, kind)), *args], cwd=app)


def menu() -> tuple[str, str]:
    print("""Antigravity 日本語化
1  見つかった両方の日本語版を作成・更新
2  デスクトップ日本語版を起動
3  IDE 日本語版を起動
4  IDE の日本語言語パックを追加
5  インストール先とコピーを表示
6  日本語版のコピーを削除して公式版に戻す
0  終了""")
    items = {"1": ("install", "all"), "2": ("open", "desktop"), "3": ("open", "ide"),
             "4": ("language-pack", "ide"), "5": ("status", "all"), "6": ("restore", "all"),
             "0": ("quit", "all")}
    choice = input("番号を入力してください > ").strip()
    if choice not in items:
        raise ValueError("0〜6 の番号を選んでください。")
    if choice == "6" and input("日本語版のコピーを削除しますか？ [y/N] ").strip().lower() != "y":
        return "quit", "all"
    return items[choice]


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity デスクトップ版と IDE の日本語化")
    parser.add_argument("action", nargs="?", choices=("status", "install", "restore", "open", "language-pack"))
    parser.add_argument("--target", choices=("all", *KINDS), default="all")
    parser.add_argument("--app", type=Path, action="append", help="元アプリのフォルダー。複数指定できます。")
    args = parser.parse_args()
    action, kind = (args.action, args.target) if args.action else menu()
    if action == "quit":
        return 0
    base = library()
    kinds = list(KINDS) if kind == "all" else [kind]
    if action == "open":
        if kind == "all":
            parser.error("open は --target desktop または --target ide を指定してください。")
        launch(base, kind)
    elif action == "restore":
        remove(base, kinds)
    else:
        targets = [t for t in discover(args.app or []) if t.kind in kinds]
        if action == "status":
            for name in kinds:
                found = [str(t.root) for t in targets if t.kind == name]
                print(f"{KINDS[name]}　公式版　{'、'.join(found) or '未検出'}")
                print(f"{KINDS[name]}　日本語版　{installed(base / name, name) or '未作成'}")
        elif action == "language-pack":
            ides = [t for t in targets if t.kind == "ide"]
            if len(ides) != 1:
                raise ValueError("IDE を1つ指定してください。例: language-pack --app <IDE のパス>")
            added = ensure_language_pack(ides[0])
            print("日本語言語パックを追加しました。" if added else "日本語言語パックは追加済みです。")
            print("IDE のコマンドパレットで Configure Display Language → 日本語 を選んで再起動してください。")
        elif targets:
            missing = [KINDS[name] for name in kinds if all(t.kind != name for t in targets)]
            if missing:
                print(f"未検出のためスキップ　{'、'.join(missing)}")
            install(base, targets)
        else:
            raise ValueError("対象が見つかりません。--app で元のアプリを指定してください。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, EOFError) as exc:
        sys.exit(f"処理を完了できませんでした。{exc}")
