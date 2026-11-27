"""Read the Electron ASAR integrity setting before changing Windows resources."""

import mmap
import struct
from pathlib import Path


# Electron's V1 fuse wire is sentinel, version byte, size byte, then ASCII states.
# https://github.com/electron/fuses/blob/main/src/config.ts
_SENTINEL = b"dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX"
_ASAR_INTEGRITY = 4


def check_desktop_integrity(executable: Path) -> None:
    """Allow an ASAR edit only if this Windows binary explicitly disables validation."""
    unknown = f"Windows 版の ASAR 整合性設定を確認できません。対象ファイル: {executable}"
    try:
        with executable.open("rb") as stream, mmap.mmap(
            stream.fileno(), 0, access=mmap.ACCESS_READ
        ) as data:
            if len(data) < 64 or data[:2] != b"MZ":
                raise ValueError(unknown)
            pe_offset = struct.unpack_from("<I", data, 60)[0]
            if pe_offset < 64 or data[pe_offset:pe_offset + 4] != b"PE\0\0":
                raise ValueError(unknown)
            pos = data.find(_SENTINEL)
            start = pos + len(_SENTINEL)
            if pos == -1 or start + 2 > len(data) or data.find(_SENTINEL, start) != -1:
                raise ValueError(unknown)
            version, size = data[start:start + 2]
            if version != 1 or size <= _ASAR_INTEGRITY or start + 2 + size > len(data):
                raise ValueError(unknown)
            state = data[start + 2 + _ASAR_INTEGRITY]
    except OSError as exc:
        raise ValueError(unknown) from exc

    if state == ord("1"):
        raise ValueError("この Windows 版は ASAR の整合性検証が有効です。日本語化を適用できません。")
    if state != ord("0"):
        raise ValueError(unknown)
