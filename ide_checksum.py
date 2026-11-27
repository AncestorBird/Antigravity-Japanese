"""Update the staged IDE's workbench resource checksum before bundle signing."""

import base64
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from discovery import IDE_PRELOAD


def update_ide_checksum(preload: Path, original: bytes, translated: bytes) -> None:
    """Update only the known preload entry, checking it against the original file."""
    relative = IDE_PRELOAD
    key = relative.relative_to("out").as_posix()
    if preload.parts[-len(relative.parts):] != relative.parts:
        raise ValueError(f"IDE の preload.js の場所を確認できません: {preload}")
    app = preload.parents[len(relative.parts) - 1]
    metadata = app / "product.json"
    if metadata.is_symlink():
        raise ValueError(f"IDE の product.json がシンボリックリンクです: {metadata}")
    raw = metadata.read_bytes()
    product = json.loads(raw)
    if not isinstance(product, dict):
        raise ValueError("IDE の product.json の形式を確認できません。")
    checksums = product.get("checksums", {})
    if not isinstance(checksums, dict):
        raise ValueError("IDE の checksums の形式を確認できません。")
    if key not in checksums:
        return

    expected = base64.b64encode(hashlib.sha256(original).digest()).decode("ascii")
    current = checksums[key]
    if current not in (expected, expected.rstrip("=")):
        raise ValueError("IDE の preload.js が製品のチェックサムと一致しません。")
    updated = base64.b64encode(hashlib.sha256(translated).digest()).decode("ascii")
    if not current.endswith("="):
        updated = updated.rstrip("=")
    if current == updated:
        return

    # Keep the release's original JSON formatting when the digest is unique.
    token = json.dumps(current).encode("ascii")
    checksums[key] = updated
    result = raw.replace(token, json.dumps(updated).encode("ascii"), 1)
    if json.loads(result) != product:
        result = (json.dumps(product, ensure_ascii=False, indent="\t") + "\n").encode("utf-8")
    with tempfile.NamedTemporaryFile(dir=app, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_bytes(result)
        shutil.copymode(metadata, temporary)
        os.replace(temporary, metadata)
    finally:
        temporary.unlink(missing_ok=True)
