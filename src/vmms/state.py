from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .manifest import Manifest
from .paths import resolve_under_root, safe_relpath, validate_server_id


def _expect(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def _is_hex_sha256(value: str) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ManagedFileRecord:
    sha256: str
    size: int
    installed_at: str | None = None
    source_url: str | None = None

    @staticmethod
    def from_dict(data: Mapping[str, Any], *, path: str) -> "ManagedFileRecord":
        _expect(isinstance(data, Mapping), f"state entry for {path!r} must be an object")
        sha256 = data.get("sha256")
        _expect(_is_hex_sha256(sha256), f"invalid sha256 in state for {path!r}")
        size = data.get("size")
        _expect(isinstance(size, int) and size >= 0, f"invalid size in state for {path!r}")
        installed_at = data.get("installed_at")
        if installed_at is not None:
            _expect(isinstance(installed_at, str) and installed_at, f"invalid installed_at for {path!r}")
        source_url = data.get("source_url")
        if source_url is not None:
            _expect(isinstance(source_url, str) and source_url, f"invalid source_url for {path!r}")
        return ManagedFileRecord(sha256=sha256, size=size, installed_at=installed_at, source_url=source_url)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"sha256": self.sha256, "size": self.size}
        if self.installed_at is not None:
            out["installed_at"] = self.installed_at
        if self.source_url is not None:
            out["source_url"] = self.source_url
        return out


@dataclass
class ServerState:
    server_id: str
    managed_files: dict[str, ManagedFileRecord]
    manifest_version: str | None = None
    last_sync: str | None = None
    schema_version: int = 1

    @staticmethod
    def empty(server_id: str) -> "ServerState":
        return ServerState(server_id=validate_server_id(server_id), managed_files={})

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "ServerState":
        _expect(isinstance(data, Mapping), "state must be an object")
        schema_version = data.get("schema_version", 1)
        _expect(schema_version == 1, f"unsupported state schema_version: {schema_version!r}")
        server_id = validate_server_id(data.get("server_id"))
        raw_mf = data.get("managed_files", {})
        _expect(isinstance(raw_mf, Mapping), "state.managed_files must be an object")
        managed: dict[str, ManagedFileRecord] = {}
        for raw_path, rec in raw_mf.items():
            norm = safe_relpath(raw_path).as_posix()
            _expect(norm not in managed, f"duplicate state path: {norm!r}")
            managed[norm] = ManagedFileRecord.from_dict(rec, path=norm)
        manifest_version = data.get("manifest_version")
        if manifest_version is not None:
            _expect(isinstance(manifest_version, str) and manifest_version, "invalid manifest_version")
        last_sync = data.get("last_sync")
        if last_sync is not None:
            _expect(isinstance(last_sync, str) and last_sync, "invalid last_sync")
        return ServerState(
            server_id=server_id,
            managed_files=managed,
            manifest_version=manifest_version,
            last_sync=last_sync,
            schema_version=schema_version,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "schema_version": self.schema_version,
            "server_id": self.server_id,
            "managed_files": {k: v.to_dict() for k, v in sorted(self.managed_files.items())},
        }
        if self.manifest_version is not None:
            out["manifest_version"] = self.manifest_version
        if self.last_sync is not None:
            out["last_sync"] = self.last_sync
        return out


def load_state(path: str | Path) -> ServerState:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    return ServerState.from_dict(data)


def save_state(state: ServerState, path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(state.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)


def compute_removals(state: ServerState, manifest: Manifest) -> list[str]:
    """Return managed paths that must be removed (present in state, absent in manifest).

    This is the ONLY set eligible for deletion. Never includes unmanaged files.
    """
    _expect(state.server_id == manifest.server_id, "server_id mismatch between state and manifest")
    manifest_paths = manifest.paths
    return sorted([p for p in state.managed_files.keys() if p not in manifest_paths])


def safe_remove_managed(profile_root: str | Path, state: ServerState, manifest: Manifest) -> list[str]:
    """Remove only files previously managed by this server that left the manifest.

    Guarantees:
    - only paths in compute_removals(state, manifest) are touched
    - each path is validated and resolved under profile_root (no traversal / no escape)
    - non-existing targets are ignored (idempotent)
    - state is updated to drop removed entries
    Returns the list of removed relative paths.
    """
    root = Path(profile_root)
    root_resolved = root.resolve()
    candidates = compute_removals(state, manifest)
    removed: list[str] = []

    for rel in candidates:
        # Double-check it's tracked (paranoia) and safe.
        if rel not in state.managed_files:
            continue
        target = resolve_under_root(root_resolved, rel)
        # Never delete the profile root itself.
        if target == root_resolved:
            raise ValueError("refusing to remove profile root")
        if target.is_symlink() or target.is_file():
            target.unlink()
            removed.append(rel)
        elif target.is_dir():
            # Only remove a directory if it was explicitly tracked as a managed path.
            # (We track files; a tracked dir means the manager owns it.)
            # Use rmdir-like safety: remove only if empty; otherwise refuse to avoid
            # deleting unknown user files inside.
            try:
                target.rmdir()
                removed.append(rel)
            except OSError as e:
                raise OSError(
                    f"refusing to remove non-empty or undeletable managed dir {rel!r}: {e}"
                ) from e
        else:
            # Missing on disk: still untrack so state converges.
            removed.append(rel)

    # Prune state entries for removed paths only.
    for rel in removed:
        state.managed_files.pop(rel, None)

    state.manifest_version = manifest.version
    state.last_sync = utc_now_iso()
    return removed
