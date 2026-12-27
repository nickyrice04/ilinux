"""Small shared helpers: refusals, hashing, canonical JSON."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import time
from pathlib import Path


def project_root() -> Path:
    here = Path(__file__).resolve()
    return next((p for p in here.parents if (p / "AGENTS.md").is_file() and (p / "summit").is_dir()), Path("/"))


class Refused(Exception):
    """A gate or precondition failed. The operation stopped before (or instead of) changing anything more."""


class PowerCut(BaseException):
    """Fault injection only: a simulated power loss. Derives from BaseException so that no ordinary
    `except Exception` handler in the engine can swallow it and carry on as if the machine stayed up."""


def need(condition: object, message: str) -> None:
    if not condition:
        raise Refused(message)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path, chunk: int = 1 << 20) -> tuple[str, int]:
    """Streaming digest and size of a regular file (never follows a final symlink)."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        need(stat.S_ISREG(os.fstat(fd).st_mode), f"not a regular file: {path}")
        h = hashlib.sha256()
        size = 0
        while True:
            block = os.read(fd, chunk)
            if not block:
                break
            h.update(block)
            size += len(block)
        return h.hexdigest(), size
    finally:
        os.close(fd)


def canonical(obj: object) -> bytes:
    """Deterministic JSON bytes (sorted keys, no whitespace variance) used for hashes of plans."""
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def pretty(obj: object) -> str:
    return json.dumps(obj, indent=1, sort_keys=True) + "\n"


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def blank_ids(text: str) -> str:
    """Remove partition UUIDs and similar identifiers before text goes into a report."""
    import re
    text = re.sub(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", "<id>", text)
    return re.sub(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", "<mac>", text)
