from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .paths import safe_relpath, validate_server_id

_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


def _expect(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def _is_hex_sha256(value: str) -> bool:
    return isinstance(value, str) and bool(_SHA256_RE.fullmatch(value))


@dataclass(frozen=True)
class ManifestFile:
    path: str
    sha256: str
    size: int
    url: str | None = None
    mode: str = "managed"

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "ManifestFile":
        _expect(isinstance(data, Mapping), "manifest file entry must be an object")
        raw_path = data.get("path")
        path = safe_relpath(raw_path).as_posix()  # validates & normalizes
        sha256 = data.get("sha256")
        _expect(_is_hex_sha256(sha256), f"invalid sha256 for {path!r}")
        size = data.get("size")
        _expect(isinstance(size, int) and size >= 0, f"invalid size for {path!r}")
        url = data.get("url")
        if url is not None:
            _expect(isinstance(url, str) and url.strip(), f"invalid url for {path!r}")
        mode = data.get("mode", "managed")
        _expect(mode == "managed", f"unsupported mode {mode!r} for {path!r} (only 'managed')")
        return ManifestFile(path=path, sha256=sha256, size=size, url=url, mode=mode)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "path": self.path,
            "sha256": self.sha256,
            "size": self.size,
            "mode": self.mode,
        }
        if self.url is not None:
            out["url"] = self.url
        return out


@dataclass(frozen=True)
class Manifest:
    server_id: str
    files: tuple[ManifestFile, ...]
    version: str | None = None
    name: str | None = None
    schema_version: int = 1

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "Manifest":
        _expect(isinstance(data, Mapping), "manifest must be an object")
        schema_version = data.get("schema_version", 1)
        _expect(schema_version == 1, f"unsupported manifest schema_version: {schema_version!r}")
        server_id = validate_server_id(data.get("server_id"))
        raw_files = data.get("files")
        _expect(isinstance(raw_files, list), "manifest.files must be a list")

        files: list[ManifestFile] = []
        seen: set[str] = set()
        for entry in raw_files:
            mf = ManifestFile.from_dict(entry)
            _expect(mf.path not in seen, f"duplicate manifest path: {mf.path!r}")
            seen.add(mf.path)
            files.append(mf)

        version = data.get("version")
        if version is not None:
            _expect(isinstance(version, str) and version.strip(), "manifest.version must be a non-empty string")
        name = data.get("name")
        if name is not None:
            _expect(isinstance(name, str) and name.strip(), "manifest.name must be a non-empty string")
        return Manifest(
            server_id=server_id,
            files=tuple(files),
            version=version,
            name=name,
            schema_version=schema_version,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "schema_version": self.schema_version,
            "server_id": self.server_id,
            "files": [f.to_dict() for f in self.files],
        }
        if self.version is not None:
            out["version"] = self.version
        if self.name is not None:
            out["name"] = self.name
        return out

    @property
    def paths(self) -> set[str]:
        return {f.path for f in self.files}

    def get(self, path: str) -> ManifestFile | None:
        norm = safe_relpath(path).as_posix()
        for f in self.files:
            if f.path == norm:
                return f
        return None


def load_manifest(path: str | Path) -> Manifest:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    return Manifest.from_dict(data)


def save_manifest(manifest: Manifest, path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
