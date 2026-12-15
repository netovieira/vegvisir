from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .manifest import Manifest, ManifestFile, load_manifest
from .paths import resolve_under_root, safe_relpath
from .state import ManagedFileRecord, ServerState, load_state, safe_remove_managed, save_state, utc_now_iso

ProgressCb = Callable[[str], None]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _noop(msg: str) -> None:
    pass


def download_bytes(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "vm-mod-server-updater"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def download_manifest(url: str) -> Manifest:
    data = download_bytes(url)
    # Parse from bytes to avoid temp file
    parsed = json.loads(data.decode("utf-8"))
    return Manifest.from_dict(parsed)


@dataclass
class SyncResult:
    server_id: str
    installed: list[str]
    updated: list[str]
    removed: list[str]
    unchanged: list[str]
    manifest_version: str | None

    @property
    def summary(self) -> str:
        return (
            f"instalados={len(self.installed)} atualizados={len(self.updated)} "
            f"removidos={len(self.removed)} inalterados={len(self.unchanged)}"
        )


def _verify(data: bytes, mf: ManifestFile) -> None:
    actual = sha256_bytes(data)
    if actual != mf.sha256:
        raise ValueError(
            f"SHA-256 divergente para {mf.path!r}: esperado {mf.sha256}, obtido {actual}"
        )
    if mf.size >= 0 and len(data) != mf.size:
        raise ValueError(f"tamanho divergente para {mf.path!r}: esperado {mf.size}, obtido {len(data)}")


def _download_cached(mf: ManifestFile, cache_root: Path, progress: ProgressCb) -> Path:
    """Download to cache by sha256, verifying before returning. Never writes directly to profile."""
    cache_root.mkdir(parents=True, exist_ok=True)
    cached = resolve_under_root(cache_root, mf.sha256)
    if cached.exists():
        data = cached.read_bytes()
        try:
            _verify(data, mf)
            return cached
        except ValueError:
            cached.unlink(missing_ok=True)
    if not mf.url:
        raise ValueError(f"arquivo {mf.path!r} não tem URL e não está em cache")
    progress(f"baixando {mf.path}")
    data = download_bytes(mf.url)
    _verify(data, mf)
    # atomic write to cache
    tmp = cached.with_suffix(cached.suffix + ".part")
    tmp.write_bytes(data)
    tmp.replace(cached)
    return cached


def sync_server(
    server_id: str,
    manifest_url: str,
    profile_root: Path,
    state_file: Path,
    cache_root: Path,
    progress: ProgressCb = _noop,
) -> SyncResult:
    """Synchronize ONE server profile safely.

    - downloads/validates manifest and files
    - applies files atomically (via tmp + replace) into the isolated profile
    - removes ONLY managed files that left the manifest
    - never touches unmanaged files
    """
    manifest = download_manifest(manifest_url)
    manifest_cache = cache_root.parent / "manifests" / f"{server_id}.json"
    manifest_cache.parent.mkdir(parents=True, exist_ok=True)
    manifest_cache.write_text(
        __import__("json").dumps(manifest.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    if manifest.server_id != server_id:
        raise ValueError(
            f"manifest.server_id {manifest.server_id!r} != esperado {server_id!r}"
        )

    profile_root = profile_root.resolve()
    profile_root.mkdir(parents=True, exist_ok=True)

    if state_file.exists():
        state = load_state(state_file)
    else:
        state = ServerState.empty(server_id)
    if state.server_id != server_id:
        raise ValueError(f"state.server_id {state.server_id!r} != esperado {server_id!r}")

    installed: list[str] = []
    updated: list[str] = []
    unchanged: list[str] = []

    for mf in manifest.files:
        rel = safe_relpath(mf.path).as_posix()
        target = resolve_under_root(profile_root, rel)
        existing = state.managed_files.get(rel)
        if (
            target.exists()
            and existing is not None
            and existing.sha256 == mf.sha256
            and existing.size == mf.size
        ):
            unchanged.append(rel)
            continue

        src = _download_cached(mf, cache_root, progress)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".vmms-tmp")
        shutil.copyfile(src, tmp)
        tmp.replace(target)

        rec = ManagedFileRecord(
            sha256=mf.sha256,
            size=mf.size,
            installed_at=utc_now_iso(),
            source_url=mf.url,
        )
        if existing is None:
            installed.append(rel)
        else:
            updated.append(rel)
        state.managed_files[rel] = rec

    removed = safe_remove_managed(profile_root, state, manifest)
    state.manifest_version = manifest.version
    state.last_sync = utc_now_iso()
    save_state(state, state_file)

    return SyncResult(
        server_id=server_id,
        installed=installed,
        updated=updated,
        removed=removed,
        unchanged=unchanged,
        manifest_version=manifest.version,
    )
