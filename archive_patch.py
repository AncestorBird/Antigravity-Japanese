"""Read an Electron ASAR and replace Antigravity Desktop's packed preload."""

from __future__ import annotations

import hashlib
import json
import os
import struct
from pathlib import Path
from typing import BinaryIO


def _read_header(stream: BinaryIO) -> tuple[bytes, int]:
    prefix = stream.read(16)
    if len(prefix) != 16:
        raise ValueError("ASAR のヘッダーが途中で切れています。")
    magic, header_size, pickle_size, json_size = struct.unpack("<4I", prefix)
    padded_size = (json_size + 3) & ~3
    payload_offset = 8 + header_size
    if (magic != 4 or header_size != padded_size + 8 or pickle_size != padded_size + 4
            or payload_offset > os.fstat(stream.fileno()).st_size or json_size > 64 * 1024**2):
        raise ValueError("対応していない ASAR ヘッダーです。")
    return stream.read(json_size), payload_offset


def asar_header_digest(archive: Path) -> str:
    """Return the raw header JSON digest used by ElectronAsarIntegrity."""
    with archive.open("rb") as stream:
        raw, _ = _read_header(stream)
    return hashlib.sha256(raw).hexdigest()


def _entry(header: dict, path: str) -> dict:
    node = header
    for part in path.split("/"):
        if not isinstance(node, dict) or not isinstance(node.get("files"), dict):
            raise ValueError(f"ASAR 内に {path} がありません。")
        node = node["files"].get(part)
    if not isinstance(node, dict):
        raise ValueError(f"ASAR 内に {path} がありません。")
    return node


def _packed_bytes(stream: BinaryIO, base: int, node: dict, limit: int) -> bytes:
    offset, size = node.get("offset"), node.get("size")
    if (node.get("unpacked") or "link" in node or "files" in node
            or not isinstance(offset, str) or not offset.isascii() or not offset.isdigit()
            or type(size) is not int or not 0 <= size <= limit):
        raise ValueError("ASAR 内のファイル形式に対応していません。")
    start = base + int(offset)
    if start + size > os.fstat(stream.fileno()).st_size:
        raise ValueError("ASAR 内のファイルデータが途中で切れています。")
    stream.seek(start)
    return stream.read(size)


def _desktop_header(stream: BinaryIO) -> tuple[dict, int, dict]:
    raw, base = _read_header(stream)
    header = json.loads(raw.decode("utf-8"))
    package = json.loads(_packed_bytes(stream, base, _entry(header, "package.json"), 1024**2))
    if (not isinstance(package, dict) or package.get("name") != "antigravity"
            or package.get("productName") != "Antigravity"
            or package.get("main") not in ("dist/main.js", "./dist/main.js")):
        raise ValueError("Antigravity デスクトップ版のパッケージを識別できません。")
    _entry(header, "dist/main.js")
    return header, base, _entry(header, "dist/preload.js")


def desktop_recognized(archive: Path) -> bool:
    try:
        with archive.open("rb") as stream:
            _, base, preload = _desktop_header(stream)
            _packed_bytes(stream, base, preload, 64 * 1024**2)
        return True
    except (OSError, ValueError, RecursionError):
        return False


def desktop_payload(archive: Path, suffix: bytes) -> bytes:
    """Append UI code to the preload while retaining other entries and their offsets."""
    with archive.open("rb") as stream:
        header, base, preload = _desktop_header(stream)
        original = _packed_bytes(stream, base, preload, 64 * 1024**2)
        replacement = original + b"\n" + suffix
        stream.seek(base)
        payload = stream.read()

    # The old bytes remain unreferenced. Existing links, unpacked flags, file
    # offsets, ordering entries and unrelated integrity records remain intact.
    preload["offset"] = str(len(payload))
    preload["size"] = len(replacement)
    if "integrity" in preload:
        integrity = preload["integrity"]
        if not isinstance(integrity, dict) or integrity.get("algorithm") != "SHA256":
            raise ValueError("未対応の ASAR ファイル整合性方式です。")
        if integrity.get("hash") != hashlib.sha256(original).hexdigest():
            raise ValueError("ASAR 内の preload.js の整合性を確認できません。")
        block = integrity.get("blockSize")
        if type(block) is not int or block <= 0:
            raise ValueError("ASAR の整合性ブロックサイズが不正です。")
        integrity["hash"] = hashlib.sha256(replacement).hexdigest()
        integrity["blocks"] = [
            hashlib.sha256(replacement[i:i + block]).hexdigest()
            for i in range(0, len(replacement), block)
        ]

    raw = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    padding = b"\0" * (-len(raw) % 4)
    pickle_size = 4 + len(raw) + len(padding)
    prefix = struct.pack("<4I", 4, 4 + pickle_size, pickle_size, len(raw))
    return b"".join((prefix, raw, padding, payload, replacement))
