from __future__ import annotations

import re
from pathlib import Path

_SERVER_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def validate_server_id(server_id: str) -> str:
    """Validate server_id is a safe slug (also safe as a filename component)."""
    if not isinstance(server_id, str) or not _SERVER_ID_RE.fullmatch(server_id):
        raise ValueError(
            f"invalid server_id {server_id!r}: expected slug matching [A-Za-z0-9][A-Za-z0-9._-]{{0,127}}"
        )
    return server_id


def safe_relpath(path: str) -> Path:
    """Validate a manifest/state relative path and return a normalized Path.

    Rules (anti path-traversal):
    - must be a non-empty string
    - must not be absolute
    - must not contain backslashes (ambiguous on Linux, traversal vector on Windows)
    - must not contain NUL
    - must not contain '.' or '..' segments
    - must normalize to a non-empty relative path
    """
    if not isinstance(path, str) or not path.strip():
        raise ValueError("path must be a non-empty string")
    if "\x00" in path:
        raise ValueError("path contains NUL byte")
    if "\\" in path:
        raise ValueError(f"path contains backslash (not allowed): {path!r}")
    # Reject obvious absolute forms (posix and windows-like)
    if path.startswith("/") or (len(path) >= 2 and path[1] == ":"):
        raise ValueError(f"absolute path not allowed: {path!r}")

    p = Path(path)
    if p.is_absolute():
        raise ValueError(f"absolute path not allowed: {path!r}")

    # Reject dot segments by inspecting raw components too (Path.parts normalizes '.').
    raw_parts = path.replace("\\", "/").split("/")
    for part in raw_parts:
        if part in ("", ".", ".."):
            raise ValueError(f"path contains forbidden segment {part!r}: {path!r}")

    parts = p.parts
    if not parts:
        raise ValueError("path is empty")
    for part in parts:
        if part in ("", ".", ".."):
            raise ValueError(f"path contains forbidden segment {part!r}: {path!r}")
        # Extra paranoia: no drive-like or separator remnants
        if "/" in part or "\\" in part:
            raise ValueError(f"path contains invalid segment {part!r}: {path!r}")

    normalized = Path(*parts)
    if normalized == Path("."):
        raise ValueError("path resolves to current directory")
    return normalized


def resolve_under_root(root: Path, relpath: str | Path) -> Path:
    """Resolve relpath under root and guarantee the result stays inside root.

    Protects against traversal and symlink escapes.
    """
    root_resolved = root.resolve()
    rel = safe_relpath(str(relpath)) if not isinstance(relpath, Path) else safe_relpath(relpath.as_posix())
    candidate = (root_resolved / rel)
    # Resolve to collapse any symlinks in existing prefix; for non-existing targets
    # resolve() still works on Linux and will keep the non-existing tail.
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as e:
        raise ValueError(
            f"path escapes root: {relpath!r} -> {resolved} (root {root_resolved})"
        ) from e
    return resolved
